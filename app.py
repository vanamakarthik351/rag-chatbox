"""
app.py — Streamlit UI: login/signup, then course library (multi-doc, per-account)
+ Chat / Flashcards / Quiz / Notes Generator tabs.

Run with: streamlit run app.py
"""
import json
import os
import time
from datetime import datetime, timezone

import streamlit as st
from dotenv import load_dotenv

load_dotenv()  # picks up GROQ_API_KEY / etc. from .env

import auth
import config
import ui_theme
from generate import generate_answer
from ingest import hash_file, ingest_pdf
from library import list_library, remove_document
from notes_generator import generate_notes_pdf
from retrieve import format_context, get_relevant_chunks
from study_tools import generate_flashcards, generate_quiz

st.set_page_config(page_title="RAG Chatbox", page_icon="📄", layout="centered")
ui_theme.inject_custom_css(st)


# ---------------------------------------------------------------------------
# Auth gate - nothing below this runs until the user is logged in
# ---------------------------------------------------------------------------
st.session_state.setdefault("authenticated", False)
st.session_state.setdefault("username", None)
st.session_state.setdefault("display_name", None)


def render_auth_page():
    st.title("RAG Chatbox")
    st.caption("Sign in to access your personal document library.")

    left, mid, right = st.columns([1, 2, 1])
    with mid:
        st.markdown('<div class="auth-card">', unsafe_allow_html=True)
        tab_login, tab_signup = st.tabs(["Log In", "Sign Up"])

        with tab_login:
            with st.form("login_form"):
                login_username = st.text_input("Username", key="login_username")
                login_password = st.text_input("Password", type="password", key="login_password")
                login_submitted = st.form_submit_button("Log In", type="primary", use_container_width=True)

            if login_submitted:
                result = auth.authenticate(login_username, login_password)
                if result["status"] == "ok":
                    st.session_state.authenticated = True
                    st.session_state.username = result["username"]
                    st.session_state.display_name = result["display_name"]
                    st.rerun()
                elif result["status"] == "no_account":
                    st.error("No account found with that username. Please sign up first.")
                elif result["status"] == "wrong_password":
                    st.error("Incorrect password. Please try again.")
                else:
                    st.error(result.get("reason", "Couldn't log in."))

        with tab_signup:
            with st.form("signup_form"):
                signup_username = st.text_input("Choose a username", key="signup_username")
                signup_password = st.text_input("Choose a password", type="password", key="signup_password")
                signup_confirm = st.text_input("Confirm password", type="password", key="signup_confirm")
                signup_submitted = st.form_submit_button("Create Account", type="primary", use_container_width=True)

            if signup_submitted:
                if signup_password != signup_confirm:
                    st.error("Passwords don't match.")
                else:
                    result = auth.create_user(signup_username, signup_password)
                    if result["status"] == "ok":
                        st.success("Account created! Switch to the Log In tab to sign in.")
                    else:
                        st.error(result["reason"])

        st.markdown('</div>', unsafe_allow_html=True)


if not st.session_state.authenticated:
    render_auth_page()
    st.stop()

owner = st.session_state.username

if not os.environ.get("GROQ_API_KEY"):
    st.error(
        "**No Groq API key found.** This app can't answer questions until it has one.\n\n"
        "1. Get a free key from console.groq.com (no credit card needed)\n"
        "2. Open the `.env` file in this project folder\n"
        "3. Replace `your-groq-key-here` with your real key, save, and restart the app"
    )
    st.stop()


# ---------------------------------------------------------------------------
# Logging - every chat query, its retrieved chunks, and the final answer
# ---------------------------------------------------------------------------
def log_query(question, chunks, answer, active_hashes, elapsed):
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "owner": owner,
        "active_hashes": list(active_hashes),
        "question": question,
        "retrieved_chunks": [
            {"source": c["source"], "page": c["page"], "distance": round(c["distance"], 4), "preview": c["text"][:200]}
            for c in chunks
        ],
        "answer": answer,
        "elapsed_seconds": round(elapsed, 2),
    }
    with open(config.LOG_PATH, "a") as f:
        f.write(json.dumps(entry) + "\n")


# ---------------------------------------------------------------------------
# Session state
# ---------------------------------------------------------------------------
st.session_state.setdefault("active_hashes", set())
st.session_state.setdefault("messages", [])
st.session_state.setdefault("flashcards", [])
st.session_state.setdefault("quiz", [])
st.session_state.setdefault("quiz_submitted", False)

st.title("RAG Chatbox")
st.caption("Upload PDFs, then chat, generate flashcards/quizzes, or turn any topic into an illustrated notes PDF.")

# ---------------------------------------------------------------------------
# Sidebar - account + course library (multi-document, per-account)
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown(f"**Signed in as** `{st.session_state.display_name}`")
    if st.button("Log out", use_container_width=True):
        st.session_state.clear()
        st.rerun()

    st.divider()
    st.header("Course Library")
    uploaded_files = st.file_uploader(
        "Upload PDFs", type=["pdf"], accept_multiple_files=True,
        help="Upload one or more PDFs. Re-uploading the same file is instant, it's skipped, not re-processed.",
    )

    if uploaded_files:
        for uf in uploaded_files:
            file_bytes = uf.getvalue()
            size_mb = len(file_bytes) / (1024 * 1024)
            if size_mb > config.MAX_PDF_MB:
                st.error(f"{uf.name}: {size_mb:.1f} MB exceeds the {config.MAX_PDF_MB} MB limit.")
                continue

            file_hash = hash_file(file_bytes)
            already_active = file_hash in st.session_state.active_hashes
            result = ingest_pdf(file_bytes, uf.name, owner=owner)

            if result["status"] == "indexed":
                st.success(f"Indexed {uf.name}: {result['pages']} pages -> {result['chunks']} chunks.")
                st.session_state.active_hashes.add(file_hash)
            elif result["status"] == "skipped" and not already_active:
                st.info(f"{uf.name} was already in your library - selected it for you.")
                st.session_state.active_hashes.add(file_hash)
            elif result["status"] == "error":
                st.error(f"{uf.name}: {result['reason']}")

    library = list_library(owner=owner)
    if library:
        st.caption("Select which documents are in scope right now:")
        for doc in library:
            key = f"lib_active_{owner}_{doc['file_hash']}"
            if key not in st.session_state:
                st.session_state[key] = doc["file_hash"] in st.session_state.active_hashes

            col1, col2 = st.columns([5, 1])
            with col1:
                is_checked = st.checkbox(
                    f"{doc['source']} ({doc['page_count']}p, {doc['chunk_count']} chunks)",
                    key=key,
                )
            with col2:
                remove_clicked = st.button("Remove", key=f"lib_remove_{doc['file_hash']}", help=f"Remove {doc['source']}")

            if is_checked:
                st.session_state.active_hashes.add(doc["file_hash"])
            else:
                st.session_state.active_hashes.discard(doc["file_hash"])

            if remove_clicked:
                remove_document(doc["file_hash"], owner=owner)
                st.session_state.active_hashes.discard(doc["file_hash"])
                del st.session_state[key]
                st.rerun()
    else:
        st.info("Upload one or more PDFs to get started.")

    if st.button("Clear chat history"):
        st.session_state.messages = []
        st.rerun()

    with st.expander("Settings in use"):
        st.markdown(
            f"- Embedding provider: `{config.EMBEDDING_PROVIDER}`\n"
            f"- Top-k retrieval: `{config.TOP_K}`\n"
            f"- Chunk size: `~{config.CHUNK_SIZE_TOKENS} tokens`\n"
            f"- LLM: `{config.GROQ_MODEL}` (via Groq)"
        )

active_hashes = list(st.session_state.active_hashes)
active_sources = [d["source"] for d in library if d["file_hash"] in st.session_state.active_hashes]


def require_active_docs():
    if not active_hashes:
        st.warning("Select at least one document in the sidebar first.")
        return False
    return True


# ---------------------------------------------------------------------------
# Tabs
# ---------------------------------------------------------------------------
tab_chat, tab_flashcards, tab_quiz, tab_notes = st.tabs(
    ["Chat", "Flashcards", "Quiz", "Notes Generator"]
)

# --- Chat tab ---------------------------------------------------------------
with tab_chat:
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    question = st.chat_input("Ask a question about your active document(s)...")

    if question:
        if not active_hashes:
            st.warning("Select at least one document in the sidebar first.")
        else:
            st.session_state.messages.append({"role": "user", "content": question})
            with st.chat_message("user"):
                st.markdown(question)

            with st.chat_message("assistant"):
                with st.spinner("Thinking..."):
                    start = time.time()
                    chunks = get_relevant_chunks(question, active_hashes, owner=owner)
                    context = format_context(chunks)
                    try:
                        answer = generate_answer(context, question)
                    except Exception as e:
                        answer = (
                            "Something went wrong while contacting Groq. "
                            "Double-check that the API key in your .env file is correct and active, "
                            "and that you haven't hit Groq's free-tier rate limit (wait a minute and retry), "
                            f"then try again. (Technical detail: {e})"
                        )
                    elapsed = time.time() - start

                st.markdown(answer)
                with st.expander(f"Sources - {len(chunks)} chunks retrieved in {elapsed:.1f}s"):
                    if not chunks:
                        st.caption("No chunks were retrieved for this question.")
                    for c in chunks:
                        st.markdown(f"**{c['source']} - Page {c['page']}** - distance: {c['distance']:.3f}")
                        preview = c["text"][:300] + ("..." if len(c["text"]) > 300 else "")
                        st.caption(preview)

                log_query(question, chunks, answer, active_hashes, elapsed)

            st.session_state.messages.append({"role": "assistant", "content": answer})

# --- Flashcards tab ----------------------------------------------------------
with tab_flashcards:
    st.subheader("Generate flashcards")
    fc_topic = st.text_input("Topic (optional - leave blank to cover the whole document)", key="fc_topic")
    fc_count = st.slider("Number of flashcards", 4, 15, 8, key="fc_count")

    if st.button("Generate Flashcards", type="primary"):
        if require_active_docs():
            with st.spinner("Writing flashcards..."):
                try:
                    st.session_state.flashcards = generate_flashcards(active_hashes, owner=owner, topic=fc_topic, n=fc_count)
                    for i in range(len(st.session_state.flashcards)):
                        st.session_state.pop(f"reveal_{i}", None)
                    if not st.session_state.flashcards:
                        st.warning("No relevant content found for that topic.")
                except Exception as e:
                    st.error(f"Couldn't generate flashcards: {e}")

    if st.session_state.flashcards:
        st.divider()
        for i, card in enumerate(st.session_state.flashcards):
            with st.container(border=True):
                st.markdown(f"**Q{i + 1}. {card.get('question', '')}**")
                reveal_key = f"reveal_{i}"
                if st.button("Show answer", key=f"btn_{reveal_key}"):
                    st.session_state[reveal_key] = True
                if st.session_state.get(reveal_key):
                    st.success(card.get("answer", ""))
                    cite = card.get("source", "")
                    page = card.get("page", "")
                    if page:
                        st.caption(f"{cite} - Page {page}" if cite else f"Page {page}")

# --- Quiz tab ------------------------------------------------------------
with tab_quiz:
    st.subheader("Generate a quiz")
    quiz_topic = st.text_input("Topic (optional - leave blank to cover the whole document)", key="quiz_topic")
    quiz_count = st.slider("Number of questions", 3, 10, 5, key="quiz_count")

    if st.button("Generate Quiz", type="primary"):
        if require_active_docs():
            with st.spinner("Writing quiz questions..."):
                try:
                    st.session_state.quiz = generate_quiz(active_hashes, owner=owner, topic=quiz_topic, n=quiz_count)
                    st.session_state.quiz_submitted = False
                    if not st.session_state.quiz:
                        st.warning("No relevant content found for that topic.")
                except Exception as e:
                    st.error(f"Couldn't generate the quiz: {e}")

    if st.session_state.quiz:
        st.divider()
        with st.form("quiz_form"):
            selections = {}
            for i, q in enumerate(st.session_state.quiz):
                st.markdown(f"**Q{i + 1}. {q.get('question', '')}**")
                selections[i] = st.radio(
                    f"quiz_q_{i}", q.get("options", []), key=f"quiz_radio_{i}",
                    label_visibility="collapsed", index=None,
                )
                st.write("")
            submitted = st.form_submit_button("Submit answers")

        if submitted:
            st.session_state.quiz_submitted = True

        if st.session_state.quiz_submitted:
            correct_count = 0
            st.divider()
            st.subheader("Results")
            for i, q in enumerate(st.session_state.quiz):
                options = q.get("options", [])
                try:
                    correct_index = int(q.get("correct_index", -1))
                except (TypeError, ValueError):
                    correct_index = -1
                correct_answer = options[correct_index] if 0 <= correct_index < len(options) else None
                picked = selections.get(i)
                is_correct = picked is not None and correct_answer is not None and picked == correct_answer
                correct_count += int(is_correct)

                icon = "CORRECT" if is_correct else "INCORRECT"
                st.markdown(f"**[{icon}] Q{i + 1}. {q.get('question', '')}**")
                if not is_correct:
                    st.caption(f"You picked: {picked or '(no answer)'} - Correct: {correct_answer}")
                if q.get("explanation"):
                    cite = q.get("source", "")
                    page = q.get("page", "")
                    loc = f" ({cite}, Page {page})" if cite and page else (f" (Page {page})" if page else "")
                    st.caption(f"{q['explanation']}{loc}")

            st.success(f"Score: {correct_count} / {len(st.session_state.quiz)}")

# --- Notes Generator tab -----------------------------------------------------
with tab_notes:
    st.subheader("Turn a topic into an illustrated notes PDF")
    st.caption(
        "Generates a handwriting-style PDF with a hand-drawn diagram or chart when the "
        "topic suits one, grounded in your active document(s), with page citations."
    )
    notes_topic = st.text_input("Topic", placeholder="e.g. The water cycle", key="notes_topic")

    if st.button("Generate Notes PDF", type="primary"):
        if not notes_topic.strip():
            st.warning("Enter a topic first.")
        elif require_active_docs():
            with st.spinner("Writing notes and drawing diagrams..."):
                safe_name = "".join(c if c.isalnum() else "_" for c in notes_topic.strip())[:40] or "notes"
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                owner_dir = config.NOTES_OUTPUT_DIR / owner
                owner_dir.mkdir(exist_ok=True)
                output_path = str(owner_dir / f"{safe_name}_{timestamp}.pdf")
                result = generate_notes_pdf(active_hashes, notes_topic, output_path, active_sources, owner=owner)

            if result["status"] == "ok":
                st.success(f"Notes ready: {result['title']}")
                with open(output_path, "rb") as f:
                    st.download_button(
                        "Download PDF", f, file_name=os.path.basename(output_path),
                        mime="application/pdf",
                    )
            else:
                st.error(f"Couldn't generate notes: {result['reason']}")
