# Vexon — AI Assistant

*Everything You Need to Level Up.*

A full chat app: **FastAPI backend → Ollama (Gemma 3 4B) → React frontend**,
with accounts, persistent chat history, shareable conversation links, and
image/document understanding (OCR, PDF/DOCX/XLSX/PPTX ingestion, and RAG).

## What's new in this milestone

- **Gemma 3 instead of Qwen** — the model is now `gemma3:4b`, read entirely
  from the `OLLAMA_MODEL` environment variable (never hardcoded). If it isn't
  pulled yet, the backend shows a friendly "run `ollama pull gemma3:4b`"
  message instead of crashing (see `app/services/ollama_service.py`).
- **Image understanding** — screenshots, photos, diagrams, charts, handwritten
  notes, tables, flowcharts, and scanned images are OCR'd and sent to Gemma 3
  as vision input, combined with the OCR'd text.
- **PDF understanding** — every page is read (including OCR for scanned
  pages). "Summarize/explain this PDF"-style questions read and summarize
  every page and merge those into one complete explanation (map-reduce),
  never just the first/last page. Specific questions ("what does page 8
  say?") use semantic retrieval over embedded chunks instead.
- **More file types** — DOCX, TXT, CSV, XLSX, PPTX, and ZIP (contents listed)
  are all supported, on top of PDFs and images.
- **ChatGPT-style uploads** — attached files show up as chips inside the
  chat itself (📄/🖼/📊), with upload progress and click-to-preview, instead
  of a separate upload section.
- **Accounts** — email/password registration and login (JWT bearer tokens),
  backed by SQLite via SQLAlchemy (`backend/app/models.py`, `app/routers/auth.py`).
- **Profile page** — view your account, update your display name, log out.
- **New chat + history sidebar** — every conversation is saved per-account
  and titled automatically from its first message; click to resume, double-click
  a title to rename, hover to delete.
- **Share** — turn any conversation into a public, read-only link
  (`/share/<token>`) that doesn't require login. Revoke it any time from the
  same dialog.
- **General-purpose assistant** — the system prompt no longer skews toward
  gaming/PC topics. It's a general assistant that follows whatever the user
  brings (writing, coding, research, planning, everyday questions, etc.).

## "Continue with Google" setup

1. Google Cloud Console -> APIs & Services -> Credentials -> **Create OAuth client ID** (Web application).
2. Add `http://localhost:5173` under **Authorized JavaScript origins**.
3. Put the client id in `backend/.env` as `GOOGLE_CLIENT_ID=...` and in `frontend/.env` as `VITE_GOOGLE_CLIENT_ID=...`.
4. Restart both servers. Microsoft / Apple buttons are placeholders ("Soon") for now.

## Prerequisites (on your machine, not this sandbox)

- Python 3.11+
- Node.js 18+
- An NVIDIA GPU (recommended; gemma3:4b is small enough to run acceptably on
  CPU too, just slower)
- [Ollama](https://ollama.com) installed
- The `tesseract-ocr` system package (for OCR on images/scanned PDF pages):
  - Debian/Ubuntu: `sudo apt-get install tesseract-ocr`
  - macOS: `brew install tesseract`
  - Windows: install from the [tesseract-ocr project](https://github.com/UB-Mannheim/tesseract/wiki)

## 1. Install and start Ollama

```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama pull gemma3:4b
ollama pull nomic-embed-text   # embeddings, used for PDF/document retrieval
curl http://localhost:11434/api/tags   # confirm it's up
```

## 2. Run the backend

```bash
cd backend
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
# IMPORTANT: set a real JWT_SECRET_KEY in .env before using this anywhere
# but your own machine, e.g.:
#   python -c "import secrets; print(secrets.token_hex(32))"
uvicorn app.main:app --reload --port 8000
```

On first run this creates `backend/app.db` (SQLite) with `users`,
`conversations`, and `messages` tables — no separate migration step needed.

Verify:
```bash
curl http://localhost:8000/health
# {"status":"ok","ollama_connected":true,"model":"gemma3:4b"}
```

## 3. Run the frontend

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

Open the URL Vite prints (default `http://localhost:5173`). Create an
account, and you're in.

## How auth + history work

- Every API call other than `/health`, `/api/auth/register`, `/api/auth/login`,
  and the public `GET /api/conversations/shared/{token}` requires an
  `Authorization: Bearer <token>` header. The frontend stores the token in
  `localStorage` and attaches it automatically.
- Sending a message with no active conversation creates one first
  (`POST /api/conversations`), then streams the reply via `POST /api/chat`
  with that `conversation_id`, which persists both turns.
- Sharing calls `POST /api/conversations/{id}/share`, which mints (or reuses)
  a random `share_token` and flips `is_shared` on. The public route only
  serves conversations where `is_shared` is true, and revoking sharing flips
  it back off without deleting the token (so re-sharing reuses the same link).

## What's intentionally NOT here yet

- OAuth/social login, password reset flows, email verification
- Multi-user collaboration on a single conversation
- Docker/deployment config
- Historical attachment chips after reloading/switching conversations (the
  chip only renders for the turn in which it was just sent, in this session;
  the file itself is still safely stored and retrievable via its attachment
  ID — re-rendering old chips just isn't wired up yet)

## How image/PDF/document understanding works

- **Images**: OCR'd with Tesseract on upload; the OCR text *and* the raw
  image bytes are both sent to Gemma 3 as vision input on the turn you
  attach them.
- **PDFs/DOCX/TXT/CSV/XLSX/PPTX**: extracted on upload (OCR'ing any scanned
  PDF pages), chunked, and embedded with `nomic-embed-text` for retrieval.
  - Whole-document questions ("summarize this", "what is this about") skip
    retrieval entirely: every page is summarized, then the summaries are
    merged into one complete explanation (map-reduce) — see
    `app/services/rag_service.py::summarize_whole_document`.
  - Specific questions ("what does page 8 say", "what are the advantages")
    use semantic retrieval: the question is embedded, the closest chunks are
    found by cosine similarity, and neighboring chunks are merged in so
    context isn't fragmented.
- **ZIP**: contents are listed, not extracted/summarized, per spec.
- If the `nomic-embed-text` model isn't pulled, embeddings are skipped
  gracefully and retrieval falls back to raw extracted text rather than
  failing the upload.

## Known limitation of this delivery

This was built and reviewed in a sandbox without GPU access, without
`tesseract-ocr` installed, and without outbound access to
`localhost:11434` or the internet (so `pip install` / `npm install`
couldn't actually be run here). What was verified in-sandbox:

- Every backend Python file (including the new upload/RAG/OCR services)
  compiles cleanly with `ast.parse`.
- The full request flow was traced by hand end-to-end (upload → extract →
  chunk → embed → chat → retrieval/summarization → stream).

Please run `pip install -r requirements.txt` and `npm install` for real on
your machine, then hit `/health` first thing — if `ollama_connected` is
`false`, debug that before anything else. If image OCR silently returns no
text, double check `tesseract` is actually on your `PATH` (`tesseract --version`).
