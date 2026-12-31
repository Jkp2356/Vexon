# VEXON

A chat assistant that runs on a local model: React frontend, FastAPI backend, Gemma 3 4B through Ollama.

## Features

- Streaming replies, with copy and regenerate actions
- Email/password accounts (JSON Web Token) and optional Google sign-in
- Chat history stored in SQLite, with rename, delete and read-only share links
- File uploads: images, PDF, DOCX, TXT, CSV, XLSX and PPTX, with OCR and retrieval over documents
- Voice input using the browser's Web Speech API
- Light, dark and system themes

## Tech stack

| Layer | Tools |
|---|---|
| Frontend | React 18, Vite, Tailwind CSS |
| Backend | FastAPI, SQLAlchemy, SQLite |
| Models | Ollama: `gemma3:4b` (chat), `nomic-embed-text` (embeddings) |
| Documents | PyMuPDF, Tesseract OCR, NumPy |

## Setup

You need Python 3.11+, Node.js 18+, [Ollama](https://ollama.com) and Tesseract OCR.

```bash
ollama pull gemma3:4b
ollama pull nomic-embed-text
```

Backend:

```bash
cd ai-chatbot-mvp/backend
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env            # set JWT_SECRET_KEY
uvicorn app.main:app --reload --port 8000
```

Frontend, in a second terminal:

```bash
cd ai-chatbot-mvp/frontend
npm install
cp .env.example .env
npm run dev
```

Open `http://localhost:5173`.

For Google sign-in, set `GOOGLE_CLIENT_ID` in the backend `.env` and `VITE_GOOGLE_CLIENT_ID` in the frontend `.env`.
