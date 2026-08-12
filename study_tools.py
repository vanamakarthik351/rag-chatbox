"""
study_tools.py — Generate flashcards and multiple-choice quiz questions grounded
in the active document(s), reusing the retrieval pipeline and Groq client.
"""
import config
from generate import _get_client
from json_utils import parse_json_response
from retrieve import get_relevant_chunks, format_context


def _flashcard_system_prompt(n: int) -> str:
    return f"""You create study flashcards from document excerpts. Use ONLY the excerpts provided -- never general knowledge.

Return ONLY valid JSON (no markdown fences, no commentary) in this exact shape:
{{"flashcards": [{{"question": "...", "answer": "...", "page": <int>, "source": "..."}}]}}

Rules:
- Generate exactly {n} flashcards
- Each answer must be traceable to the excerpts; set "page" to the page number it came from
- Set "source" to the document name shown in the excerpt label (repeat it even if there's only one document)
- Questions should test understanding, not just word-for-word recall
- Keep answers concise (1-3 sentences)"""


def _quiz_system_prompt(n: int) -> str:
    return f"""You create multiple-choice quiz questions from document excerpts. Use ONLY the excerpts provided -- never general knowledge.

Return ONLY valid JSON (no markdown fences, no commentary) in this exact shape:
{{"questions": [{{"question": "...", "options": ["...", "...", "...", "..."], "correct_index": 0, "page": <int>, "source": "...", "explanation": "..."}}]}}

Rules:
- Generate exactly {n} questions
- Exactly 4 options per question, only one correct
- "correct_index" is the 0-based index (0-3) of the correct option
- "explanation" briefly says why the correct answer is right, citing the page
- Set "source" to the document name shown in the excerpt label (repeat it even if there's only one document)
- Base every question strictly on the excerpts, and vary difficulty across the set"""


def _topic_context(file_hashes, owner: str, topic: str, top_k: int) -> str:
    """Retrieve context for a topic. With no topic given, sample broadly instead
    of anchoring on a single arbitrary query, for better coverage of the document."""
    query = topic.strip() if topic and topic.strip() else "key concepts, definitions, and main ideas"
    chunks = get_relevant_chunks(query, file_hashes, owner=owner, top_k=top_k)
    return format_context(chunks)


def generate_flashcards(file_hashes, owner: str = config.DEFAULT_OWNER, topic: str = "", n: int = 8) -> list[dict]:
    """Return a list of {question, answer, page, source} dicts, or [] if no context found."""
    context = _topic_context(file_hashes, owner, topic, top_k=max(n, 8))
    if not context:
        return []

    client = _get_client()
    user_message = f"Document excerpts:\n\n{context}\n\nGenerate {n} flashcards from these excerpts."

    response = client.chat.completions.create(
        model=config.GROQ_MODEL,
        max_tokens=config.STUDY_MAX_TOKENS,
        messages=[
            {"role": "system", "content": _flashcard_system_prompt(n)},
            {"role": "user", "content": user_message},
        ],
    )
    data = parse_json_response(response.choices[0].message.content)
    return data.get("flashcards", [])


def generate_quiz(file_hashes, owner: str = config.DEFAULT_OWNER, topic: str = "", n: int = 5) -> list[dict]:
    """Return a list of {question, options, correct_index, page, source, explanation} dicts."""
    context = _topic_context(file_hashes, owner, topic, top_k=max(n + 3, 8))
    if not context:
        return []

    client = _get_client()
    user_message = f"Document excerpts:\n\n{context}\n\nGenerate {n} multiple-choice questions from these excerpts."

    response = client.chat.completions.create(
        model=config.GROQ_MODEL,
        max_tokens=config.STUDY_MAX_TOKENS,
        messages=[
            {"role": "system", "content": _quiz_system_prompt(n)},
            {"role": "user", "content": user_message},
        ],
    )
    data = parse_json_response(response.choices[0].message.content)
    return data.get("questions", [])
