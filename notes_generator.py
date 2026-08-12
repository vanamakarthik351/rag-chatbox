"""
notes_generator.py — Topic name -> grounded, illustrated "handwritten" notes PDF.

Three stages:
  1. generate_notes_content() -- retrieve context for the topic, ask Groq for
     structured notes (sections + an optional diagram spec) as JSON.
  2. render_diagram() -- turn the diagram spec into a hand-drawn-style PNG
     using matplotlib's xkcd sketch mode (no external drawing tools needed).
  3. build_notes_pdf() -- lay the notes + diagram out as a PDF using a
     handwriting font (reportlab), styled like a notebook page.

generate_notes_pdf() runs all three and returns a summary dict.
"""
import logging
import os

import config
from generate import _get_client
from json_utils import parse_json_response
from retrieve import get_relevant_chunks, format_context

logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)


# ---------------------------------------------------------------------------
# Stage 1: content generation
# ---------------------------------------------------------------------------
NOTES_SYSTEM_PROMPT = """You create structured study notes from document excerpts on a specific topic. Use ONLY the excerpts provided -- never general knowledge.

Return ONLY valid JSON (no markdown fences, no commentary) in this exact shape:
{
  "title": "Short topic title",
  "sections": [
    {"heading": "...", "bullets": ["...", "..."], "pages": [<int>, ...]}
  ],
  "diagram": {
    "type": "flowchart",
    "title": "...",
    "nodes": [{"id": "a", "label": "..."}],
    "edges": [{"from": "a", "to": "b"}]
  }
}

Rules for sections:
- 3 to 6 sections, each with 2 to 5 short bullet points
- Every section's "pages" list must name the page(s) the content came from
- Bullets should explain the concept clearly, in your own words, not copy excerpt text verbatim

Rules for "diagram" (pick exactly one form, based on what best fits the content):
- Use "flowchart" (with "nodes"/"edges") for a process, cycle, sequence, or set of related steps -- 3 to 7 nodes
- Use "bar_chart" (with "title", "categories": [...], "values": [...]) for numeric/comparative data found in the excerpts
- Use "none" (omit nodes/edges/categories/values) if nothing in the excerpts is naturally diagrammable -- do not force one
"""


def generate_notes_content(file_hashes, topic: str, owner: str = config.DEFAULT_OWNER, top_k: int = 12) -> dict:
    """Retrieve context for `topic` and ask Groq for structured notes JSON.

    Returns {"title", "sections", "diagram"} or raises ValueError if there's
    no relevant context, or json.JSONDecodeError if the model's output can't
    be parsed (callers should catch and show a friendly retry message).
    """
    chunks = get_relevant_chunks(topic, file_hashes, owner=owner, top_k=top_k)
    context = format_context(chunks)
    if not context:
        raise ValueError("No relevant content found for this topic in the active document(s).")

    client = _get_client()
    user_message = f"Document excerpts:\n\n{context}\n\nTopic: {topic}\n\nGenerate notes on this topic from the excerpts above."

    response = client.chat.completions.create(
        model=config.GROQ_MODEL,
        max_tokens=config.STUDY_MAX_TOKENS,
        messages=[
            {"role": "system", "content": NOTES_SYSTEM_PROMPT},
            {"role": "user", "content": user_message},
        ],
    )
    data = parse_json_response(response.choices[0].message.content)
    data.setdefault("title", topic.title())
    data.setdefault("sections", [])
    data.setdefault("diagram", {"type": "none"})
    return data


# ---------------------------------------------------------------------------
# Stage 2: diagram rendering (hand-drawn style, no external tools)
# ---------------------------------------------------------------------------
def _hand_font_name():
    import matplotlib.font_manager as fm
    fm.fontManager.addfont(str(config.HAND_FONT_PATH))
    return fm.FontProperties(fname=str(config.HAND_FONT_PATH)).get_name()


def _render_flowchart(diagram: dict, output_path: str) -> bool:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.patches as mpatches

    nodes = diagram.get("nodes") or []
    edges = diagram.get("edges") or []
    if not nodes:
        return False
    nodes = nodes[:8]  # keep the diagram legible

    # Simple, reliable layout: one column if it fits comfortably, otherwise two
    # columns filled top-to-bottom then left-to-right. This favors legibility
    # over precise graph layout, which is the right tradeoff for study notes.
    n = len(nodes)
    columns = 1 if n <= 5 else 2
    rows = -(-n // columns)  # ceil division
    positions = {}
    col_width = 1.0 / columns
    for i, node in enumerate(nodes):
        col = i // rows
        row = i % rows
        x = col_width * col + col_width / 2
        y = 1 - (row + 0.5) / rows
        positions[node["id"]] = (x, y)

    hand_font = _hand_font_name()
    with plt.xkcd():
        plt.rcParams["font.family"] = hand_font
        fig, ax = plt.subplots(figsize=(7.5, max(3.5, 1.6 * rows)))
        try:
            box_w, box_h = col_width * 0.75, 0.9 / rows * 0.55
            for node in nodes:
                x, y = positions[node["id"]]
                ax.add_patch(mpatches.FancyBboxPatch(
                    (x - box_w / 2, y - box_h / 2), box_w, box_h,
                    boxstyle="round,pad=0.02", ec="black", fc="#fff6d5", lw=1.8,
                ))
                label = node.get("label", "")
                ax.text(x, y, label, ha="center", va="center", fontsize=11, wrap=True)

            for edge in edges:
                src, dst = edge.get("from"), edge.get("to")
                if src not in positions or dst not in positions:
                    continue
                x1, y1 = positions[src]
                x2, y2 = positions[dst]
                ax.annotate(
                    "", xy=(x2, y2), xytext=(x1, y1),
                    arrowprops=dict(arrowstyle="->", lw=1.6, shrinkA=28, shrinkB=28,
                                     connectionstyle="arc3,rad=0.1"),
                )

            ax.set_xlim(0, 1)
            ax.set_ylim(0, 1)
            ax.axis("off")
            if diagram.get("title"):
                ax.set_title(diagram["title"], fontsize=16)
            plt.tight_layout()
            plt.savefig(output_path, dpi=150, transparent=True)
        finally:
            plt.close(fig)
    return True


def _render_bar_chart(diagram: dict, output_path: str) -> bool:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    categories = diagram.get("categories") or []
    values = diagram.get("values") or []
    if not categories or not values or len(categories) != len(values):
        return False

    hand_font = _hand_font_name()
    with plt.xkcd():
        plt.rcParams["font.family"] = hand_font
        fig, ax = plt.subplots(figsize=(7, 4.2))
        try:
            ax.bar(categories, values, color="#a8d8ff", edgecolor="black", linewidth=1.8)
            if diagram.get("title"):
                ax.set_title(diagram["title"], fontsize=16)
            plt.tight_layout()
            plt.savefig(output_path, dpi=150, transparent=True)
        finally:
            plt.close(fig)
    return True


def render_diagram(diagram: dict, output_path: str) -> bool:
    """Render the diagram spec to a PNG at output_path. Returns True on success,
    False if there's nothing sensible to draw (caller should just skip it)."""
    diagram_type = (diagram or {}).get("type", "none")
    try:
        if diagram_type == "flowchart":
            return _render_flowchart(diagram, output_path)
        elif diagram_type == "bar_chart":
            return _render_bar_chart(diagram, output_path)
    except Exception:
        return False
    return False


# ---------------------------------------------------------------------------
# Stage 3: PDF assembly (handwriting fonts, notebook-style page)
# ---------------------------------------------------------------------------
def _register_pdf_fonts():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    if "Caveat" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("Caveat", str(config.TITLE_FONT_PATH)))
    if "PatrickHand" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("PatrickHand", str(config.HAND_FONT_PATH)))


def _notebook_background(canvas_obj, doc):
    """Draw faint ruled lines + a margin line, notebook-paper style, on every page."""
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import letter

    width, height = letter
    canvas_obj.saveState()
    canvas_obj.setStrokeColor(HexColor("#dbe9f4"))
    canvas_obj.setLineWidth(0.6)
    y = height - 95
    while y > 40:
        canvas_obj.line(75, y, width - 45, y)
        y -= 22
    canvas_obj.setStrokeColor(HexColor("#f3b6b6"))
    canvas_obj.setLineWidth(1.3)
    canvas_obj.line(60, height - 30, 60, 35)
    canvas_obj.restoreState()


def build_notes_pdf(notes_content: dict, diagram_path: str, output_path: str, source_names: list[str]):
    from xml.sax.saxutils import escape

    from reportlab.lib.colors import HexColor
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer

    _register_pdf_fonts()

    title_style = ParagraphStyle(
        "NotesTitle", fontName="Caveat", fontSize=34, leading=38,
        alignment=TA_CENTER, textColor=HexColor("#1f2d3d"), spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "NotesSubtitle", fontName="PatrickHand", fontSize=11, leading=14,
        alignment=TA_CENTER, textColor=HexColor("#7a7a7a"), spaceAfter=20,
    )
    heading_style = ParagraphStyle(
        "SectionHeading", fontName="Caveat", fontSize=21, leading=24,
        textColor=HexColor("#2f6690"), spaceBefore=14, spaceAfter=4,
    )
    bullet_style = ParagraphStyle(
        "Bullet", fontName="PatrickHand", fontSize=13, leading=18,
        leftIndent=18, spaceAfter=3, textColor=HexColor("#222222"),
    )
    page_ref_style = ParagraphStyle(
        "PageRef", fontName="PatrickHand", fontSize=10, leading=13,
        leftIndent=18, textColor=HexColor("#8a8a8a"), spaceAfter=10,
    )

    story = [
        Paragraph(escape(notes_content.get("title", "Study Notes")), title_style),
        Paragraph(f"From: {escape(', '.join(source_names))}", subtitle_style),
    ]

    for section in notes_content.get("sections", []):
        heading = section.get("heading", "")
        if heading:
            story.append(Paragraph(escape(heading), heading_style))
        for bullet in section.get("bullets", []):
            story.append(Paragraph(f"• {escape(str(bullet))}", bullet_style))
        pages = section.get("pages") or []
        if pages:
            page_list = ", ".join(str(p) for p in pages)
            story.append(Paragraph(escape(f"Page{'s' if len(pages) > 1 else ''}: {page_list}"), page_ref_style))

    if diagram_path and os.path.exists(diagram_path):
        story.append(Spacer(1, 12))
        story.append(Image(diagram_path, width=6 * inch, height=3.4 * inch, kind="proportional"))

    doc = SimpleDocTemplate(
        output_path, pagesize=letter,
        topMargin=0.9 * inch, bottomMargin=0.7 * inch,
        leftMargin=0.9 * inch, rightMargin=0.6 * inch,
    )
    doc.build(story, onFirstPage=_notebook_background, onLaterPages=_notebook_background)


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------
def generate_notes_pdf(file_hashes, topic: str, output_path: str, source_names: list[str], owner: str = config.DEFAULT_OWNER) -> dict:
    """Run all three stages and write the final PDF to output_path.

    Returns {"status": "ok", "title": ...} or {"status": "error", "reason": ...}.
    """
    try:
        notes_content = generate_notes_content(file_hashes, topic, owner=owner)
    except ValueError as e:
        return {"status": "error", "reason": str(e)}
    except Exception as e:
        return {"status": "error", "reason": f"Couldn't generate notes content: {e}"}

    diagram_path = None
    diagram_spec = notes_content.get("diagram") or {}
    if diagram_spec.get("type") in ("flowchart", "bar_chart"):
        candidate_path = output_path.rsplit(".", 1)[0] + "_diagram.png"
        if render_diagram(diagram_spec, candidate_path):
            diagram_path = candidate_path

    try:
        build_notes_pdf(notes_content, diagram_path, output_path, source_names)
    except Exception as e:
        return {"status": "error", "reason": f"Couldn't assemble the PDF: {e}"}

    return {"status": "ok", "title": notes_content.get("title", topic)}
