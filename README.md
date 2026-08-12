# RAG Chatbox

Sign in, upload PDFs, then:
- **Chat** with them and get answers grounded strictly in the document, with page citations like `(Page 4)`
- Generate **flashcards** and **quizzes** to study from
- Turn any topic into an **illustrated, handwriting-style notes PDF** with hand-drawn diagrams/charts
- Build a **multi-document course library** and ask questions across several documents at once

Every account has its own private library — nobody else can see your documents, even if someone else uploads a file with identical content.

Runs entirely on free services: local embeddings (no key needed) + Groq's free-tier API for all AI generation (no credit card needed). Dark themed UI out of the box.

## How it works

- **Auth** (`auth.py`): local username/password accounts. Passwords are salted and hashed (PBKDF2-SHA256) before ever touching disk — never stored in plaintext.
- **Indexing** (`ingest.py`): extracts text per page (PyMuPDF) → splits into overlapping chunks tagged with page numbers → embeds each chunk → stores in a persistent Chroma vector index, tagged with an `owner`. Re-uploading a file you've already indexed is a no-op — no wasted re-embedding.
- **Library** (`library.py`): the list of documents in your library is derived directly from what's stored in Chroma under your account, so there's nothing to keep in sync.
- **Retrieval** (`retrieve.py`): embeds the question, runs an approximate-nearest-neighbor search (Chroma's HNSW index) scoped to your active document(s) *and* your account — this is what actually enforces privacy between accounts.
- **Chat generation** (`generate.py`): sends the retrieved, page-labeled chunks to Groq (Llama 3.3 70B by default) with a system prompt that forbids answering from general knowledge and requires page citations.
- **Study tools** (`study_tools.py`): same retrieval pipeline, prompts Groq for structured JSON flashcards or multiple-choice quiz questions.
- **Notes generator** (`notes_generator.py`): retrieves context for a topic, asks Groq for structured notes + an optional diagram spec, renders the diagram hand-drawn-style (matplotlib's "xkcd" sketch mode), and lays it out as a PDF with real handwriting fonts and a notebook-style background (reportlab).
- **UI** (`app.py` + `ui_theme.py` + `.streamlit/config.toml`): login/signup gate, then a library sidebar and four tabs, styled with a dark theme and custom CSS.

## Project structure

```
rag-chatbox/
├── app.py                 # Streamlit entrypoint — auth gate + sidebar library + 4 tabs
├── auth.py                  # Username/password accounts (salted PBKDF2 hashes)
├── ui_theme.py                # Custom CSS for the dark theme
├── .streamlit/config.toml       # Base dark theme colors
├── ingest.py                      # Upload → extract → chunk → embed → store (per-owner)
├── retrieve.py                      # Embed query → vector search → format context (per-owner)
├── generate.py                        # Build prompt → call Groq API → return answer (Chat tab)
├── study_tools.py                       # Flashcard + quiz generation
├── notes_generator.py                     # Topic → illustrated notes PDF
├── library.py                               # Multi-document course library (per-owner)
├── json_utils.py                              # Shared JSON-parsing helper for LLM responses
├── config.py                                    # Chunk size, top-k, model names, fonts, etc.
├── fonts/                                         # Handwriting fonts for the notes generator
│   ├── Caveat-Bold.ttf
│   └── PatrickHand-Regular.ttf
├── chroma_db/                                       # Persistent vector store (created at runtime)
├── generated_notes/                                   # Notes PDFs land here, per-user subfolder
├── users.json                                           # Account credentials (created at runtime, git-ignored)
├── requirements.txt
├── .env.example
└── .gitignore
```

---

## 1. Local setup

**Prerequisites:** Python 3.10+ and a free Groq API key from [console.groq.com](https://console.groq.com).

```bash
# 1. Unzip and enter the project
cd rag-chatbox

# 2. Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure your API key
cp .env.example .env
# open .env and paste your GROQ_API_KEY
```

The default embedding model (`sentence-transformers`, local, free) downloads itself automatically the first time you run the app.

### Getting a free Groq API key

1. Go to **console.groq.com** and sign up (email, Google, or GitHub) — no credit card required
2. In the left menu, click **API Keys → Create API Key**
3. Copy the key immediately (it's only shown once) and paste it into `.env` as `GROQ_API_KEY=...`

Groq's free tier: ~30 requests/minute, up to 14,400 requests/day depending on the model. If you hit a rate limit, wait a minute or switch `GROQ_MODEL` in `.env` to `llama-3.1-8b-instant`.

## 2. Run it

```bash
streamlit run app.py
```

Opens at `http://localhost:8501`.

## 3. Use it

### Creating an account
On first launch you'll see a **Log In / Sign Up** screen — nothing else is accessible until you sign in.
1. Go to the **Sign Up** tab, pick a username (3+ characters) and password (6+ characters), confirm the password, and submit.
2. Switch to **Log In**, enter the same credentials, and you're in.
3. If you try to log in with a username that doesn't exist, you'll see **"No account found with that username"** — not a generic error, so you know exactly what to do (sign up). A wrong password on an existing account shows a distinct **"Incorrect password"** message.
4. Your document library, chat, flashcards, quiz, and notes are all private to your account. Click **Log out** in the sidebar any time.

### Building your library
Upload one or more PDFs in the sidebar. Each is indexed once (per account) and never re-processed on future uploads. Checkboxes let you pick which documents are "active" for chat/study right now; **Remove** deletes a document from your library entirely.

### Chat / Flashcards / Quiz / Notes Generator tabs
Same as before — see in-app captions on each tab for details. Citations automatically switch to `(filename, Page X)` format when more than one document is active.

Every chat question is logged to `query_log.jsonl` (including which account asked it) for auditing retrieval quality.

### Known limitations (by design, v1)
- Scanned/image-only PDFs have no extractable text and will report an error rather than silently failing.
- Groq's free tier is rate-limited — if you see a rate-limit error, wait a minute or switch models.
- The notes generator produces hand-drawn-style *diagrams and charts*, not real photographs.
- Accounts are stored in a single local `users.json` file — fine for personal use or a small trusted group, not a substitute for a production auth provider (no password reset flow, no email verification, no rate-limiting on login attempts).

---

## 4. Deployment

### Option A — Streamlit Community Cloud (easiest, free)

1. Push this project to a **public or private GitHub repo** (`.env` and `users.json` are git-ignored — never commit them).
2. Go to [share.streamlit.io](https://share.streamlit.io) → **New app** → pick your repo, branch, `app.py` as entrypoint.
3. Under **Advanced settings → Secrets**, add:
   ```toml
   GROQ_API_KEY = "gsk_..."
   EMBEDDING_PROVIDER = "local"
   ```
4. Deploy.

Note: Community Cloud's filesystem is ephemeral — `chroma_db/`, `generated_notes/`, and **`users.json` (accounts!) reset on redeploy/restart**. Fine for a demo; for real persistent accounts, use Option B/C with a mounted volume, or swap `auth.py`'s JSON storage for a real database.

### Option B — Railway / Option C — Render

Same as before (see previous setup) — start command:
```
streamlit run app.py --server.port $PORT --server.address 0.0.0.0
```
Add a persistent **Volume/Disk** covering the project directory if you want accounts and libraries to survive redeploys, since `users.json` and `chroma_db/` both need to persist.

### General deployment notes
- Never commit `.env` or `users.json`.
- The `fonts/` and `.streamlit/` folders must ship with the code.
- If a deployed app gets real traffic, Groq's free-tier rate limits will bite faster than on a single laptop.

---

## 5. Tuning knobs (`config.py`)

| Setting | Default | Effect |
|---|---|---|
| `TOP_K` | 5 | More chunks = more context but slower/more expensive chat answers |
| `CHUNK_SIZE_TOKENS` / `CHUNK_OVERLAP_TOKENS` | 400 / 50 | Larger chunks = more context per chunk but coarser citations |
| `STUDY_MAX_TOKENS` | 3000 | Raise if flashcards/quiz/notes get cut off for large topics |
| `EMBEDDING_PROVIDER` | `local` | `local` is free/private; `openai` costs a small amount per doc |
| `GROQ_MODEL` | `llama-3.3-70b-versatile` | Swap for `llama-3.1-8b-instant` for a much higher free-tier daily cap |

Want a different color scheme? Edit `.streamlit/config.toml` (base theme colors) and `ui_theme.py` (accents, gradients, component styling).
