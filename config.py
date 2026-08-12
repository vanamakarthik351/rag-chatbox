"""
Central configuration for the RAG chatbox.
Change values here (or via environment variables) instead of hunting through the code.
"""
import os
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
CHROMA_DIR = BASE_DIR / "chroma_db"
CHROMA_DIR.mkdir(exist_ok=True)

# ---------------------------------------------------------------------------
# Chunking
# ---------------------------------------------------------------------------
# LangChain's RecursiveCharacterTextSplitter works in characters, not tokens.
# ~4 characters per token is a standard approximation, so "~400 tokens" becomes
# ~1600 characters. This keeps chunk sizing close to the spec without pulling
# in a tokenizer just for splitting.
CHARS_PER_TOKEN = 4
CHUNK_SIZE_TOKENS = 400
CHUNK_OVERLAP_TOKENS = 50
CHUNK_SIZE = CHUNK_SIZE_TOKENS * CHARS_PER_TOKEN        # ~1600 chars
CHUNK_OVERLAP = CHUNK_OVERLAP_TOKENS * CHARS_PER_TOKEN  # ~200 chars

# ---------------------------------------------------------------------------
# Retrieval
# ---------------------------------------------------------------------------
TOP_K = 5
COLLECTION_NAME = "documents"

# ---------------------------------------------------------------------------
# Embeddings
# ---------------------------------------------------------------------------
# "local"  -> sentence-transformers, runs on your machine, no API key, no cost
# "openai" -> OpenAI text-embedding-3-small, needs OPENAI_API_KEY, small cost
EMBEDDING_PROVIDER = os.getenv("EMBEDDING_PROVIDER", "local")
LOCAL_EMBEDDING_MODEL = "all-MiniLM-L6-v2"
OPENAI_EMBEDDING_MODEL = "text-embedding-3-small"

# ---------------------------------------------------------------------------
# LLM (answer generation) — Groq (https://console.groq.com)
# ---------------------------------------------------------------------------
# Groq has a genuinely free tier (no credit card) with an OpenAI-compatible
# endpoint, so this uses the standard `openai` package pointed at Groq's base
# URL. Free-tier rate limits are per-model — llama-3.3-70b-versatile gives the
# best answer quality for this app's citation-following needs; if you hit rate
# limits, llama-3.1-8b-instant has a much higher daily cap at slightly lower quality.
GROQ_BASE_URL = "https://api.groq.com/openai/v1"
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
MAX_ANSWER_TOKENS = 1024
STUDY_MAX_TOKENS = 3000  # flashcards / quiz / notes need room for structured JSON output

# ---------------------------------------------------------------------------
# Notes generator (handwritten-style PDF with hand-drawn diagrams)
# ---------------------------------------------------------------------------
FONTS_DIR = BASE_DIR / "fonts"
TITLE_FONT_PATH = FONTS_DIR / "Caveat-Bold.ttf"       # decorative, used for titles/headings
HAND_FONT_PATH = FONTS_DIR / "PatrickHand-Regular.ttf"  # legible handwriting, used for body text
NOTES_OUTPUT_DIR = BASE_DIR / "generated_notes"
NOTES_OUTPUT_DIR.mkdir(exist_ok=True)

# ---------------------------------------------------------------------------
# Misc
# ---------------------------------------------------------------------------
LOG_PATH = BASE_DIR / "query_log.jsonl"
MAX_PDF_MB = 50

# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------
# Local username/password accounts, stored as salted PBKDF2 hashes in
# users.json (git-ignored). Every document, in every user's library, is
# tagged with an "owner" so one account never sees another's uploads.
USERS_FILE = BASE_DIR / "users.json"
DEFAULT_OWNER = "default"  # used only when a function is called without a logged-in user (e.g. tests)
