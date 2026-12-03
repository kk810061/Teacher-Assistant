# Exam & Syllabus Assistant

Two independent tools on free LLM APIs:

1. **Syllabus Chat** (done): answers questions about preloaded syllabus PDFs with unit/page citations, and suggests practice questions in the style of the material.
2. **Question Paper generator** (next): photos of question pages → formatted Word paper from your template.

Stack: FastAPI backend, Streamlit frontend, local `sentence-transformers` embeddings, Chroma vector DB, LLM calls through a fallback router over Gemini → Groq → OpenRouter free tiers.

## Setup

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env   # then add at least one API key
```

Free keys: [Gemini](https://aistudio.google.com/apikey), [Groq](https://console.groq.com/keys), [OpenRouter](https://openrouter.ai/keys). Providers without a key are skipped.

## Ingest the syllabus (admin)

Put text-based PDFs in `backend/data/syllabus/`, then from `backend/`:

```powershell
..\.venv\Scripts\python -m app.rag.ingest --dry-run   # preview units/chunks, stores nothing
..\.venv\Scripts\python -m app.rag.ingest             # embed and store
```

Units are detected from headings like `UNIT 3`, `Unit-III`, `Module 2` (`UNIT_HEADING_REGEX` in `.env` to change). Re-running replaces that file's chunks. Scanned PDFs need OCR first.

## Run

```powershell
cd backend; ..\.venv\Scripts\uvicorn app.main:app --reload
```

```powershell
.venv\Scripts\streamlit run frontend/app.py
```

API docs: http://127.0.0.1:8000/docs

## Tests and retrieval eval

```powershell
.venv\Scripts\python -m pytest
```

Write 15–20 real student questions to `backend/data/eval/questions.jsonl` (`{"question": "...", "unit": "3", "page": 42}`), then from `backend/`: `..\.venv\Scripts\python -m app.rag.evaluate`. It reports hit@k and MRR with no LLM calls; use it when changing chunk size, embedding model or `RAG_TOP_K`.

## Privacy note

Free tiers (notably Gemini's) may use submitted content for training. Syllabus excerpts and, later, exam questions are sent to these providers. A local-model provider can be added behind the same router if that's not acceptable.
