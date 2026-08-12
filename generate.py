"""
generate.py — Build the grounded prompt and call Groq for the final answer.

Groq (https://console.groq.com) exposes an OpenAI-compatible /chat/completions
endpoint, so this uses the standard `openai` Python package pointed at Groq's
base URL instead of a Groq-specific SDK.
"""
import openai

import config

SYSTEM_PROMPT = """You are a document Q&A assistant. Answer questions using ONLY the excerpts provided below — never from general knowledge.

Rules:
- Every claim in your answer must cite the page number it came from, in this exact format: (Page X)
- If excerpts are labeled with a document name (because more than one document is in scope), cite as (DocumentName, Page X) instead
- If multiple pages support the answer, cite all of them
- If the provided excerpts don't contain enough information to answer, say so clearly instead of guessing
- Be concise and direct"""

_client = None  # lazy singleton


def _get_client():
    global _client
    if _client is None:
        _client = openai.OpenAI(
            api_key=config.GROQ_API_KEY,
            base_url=config.GROQ_BASE_URL,
        )
    return _client


def build_user_message(context: str, question: str) -> str:
    return f"""Document excerpts:

{context}

Question: {question}

Answer using only the excerpts above, citing page numbers."""


def generate_answer(context: str, question: str) -> str:
    """Call the Groq API with the retrieved context and return the grounded answer."""
    if not context.strip():
        return "I don't have any relevant excerpts to answer that from this document."

    client = _get_client()
    user_message = build_user_message(context, question)

    response = client.chat.completions.create(
        model=config.GROQ_MODEL,
        max_tokens=config.MAX_ANSWER_TOKENS,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_message},
        ],
    )

    return response.choices[0].message.content
