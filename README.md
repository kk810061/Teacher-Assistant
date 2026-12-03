# Exam & Syllabus Assistant

Two independent tools on free LLM APIs:

1. **Syllabus Chat** (done): answers questions about the preloaded Maths textbooks (NCERT Ganita Prakash, Classes 6–8) with class/chapter/section/page citations, and suggests practice questions in the textbook's style.
2. **Question Paper generator** (next): photos of question pages → formatted Word paper from your template.

Stack: FastAPI backend, Streamlit frontend, local `sentence-transformers` embeddings, Chroma vector DB, LLM calls through a fallback router over Gemini → Groq → OpenRouter free tiers.

## Setup

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env   # then add at least one API key
```

Free keys: [Gemini](https://aistudio.google.com/apikey), [Groq](https://console.groq.com/keys), [OpenRouter](https://openrouter.ai/keys). Providers without a key are skipped. Gemini defaults to `gemini-4-hydrogen` with `gemini-3.8-flash` as a per-model fallback (`gemini-2.5-flash` was shut down on 2026-12-01).

## Ingest the textbooks (admin)

One folder per book, one PDF per chapter. Class and part come from the folder name:

```
backend/data/syllabus/
  Class 6/            fegp101.pdf … fegp110.pdf
  Class 7 part 1/     gegp101.pdf …
  Class 7 part 2/     gegp201.pdf …
  Class 8 part 1/  …  Class 8 part 2/  …
```

Then from `backend/`:

```powershell
..\.venv\Scripts\python -m app.rag.ingest --dry-run   # show detected chapters/pages, store nothing
..\.venv\Scripts\python -m app.rag.ingest --reset     # rebuild the whole database
..\.venv\Scripts\python -m app.rag.ingest "data/syllabus/Class 6"   # re-ingest one book
```

What ingestion does per chapter PDF:
- strips running headers/footers ("Ganita Prakash | Grade 6", "Reprint 2026-27") and figure labels;
- takes the chapter title from the running header, the chapter number from section numbering (`2.4 Ray`);
- maps printed page numbers (citations use the page printed in the book, not the PDF index);
- keeps the answer key appended to many chapters ("CHAPTER 2 — SOLUTIONS") as separate "Solutions" chunks, cited by PDF page.

Front-matter files (`*ps.pdf`) are skipped (`SYLLABUS_SKIP_GLOB`). To fix a detected title or class, add `book.json` to the book folder: `{"grade": "7", "part": "1", "skip": [], "chapter_titles": {"gegp101.pdf": "…"}}`. Scanned PDFs need OCR first. The current books take ~3 minutes on CPU (749 chunks).

### Where the database lives

Chroma runs inside the backend process (no server to install). Its files are in `backend/data/chroma/` (~18 MB for the three classes). That folder is git-ignored and fully rebuildable from the PDFs with `ingest --reset`.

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

`backend/data/eval/questions.jsonl` holds 20 student-style questions across the three classes (`{"question": "...", "grade": "7", "chapter": "2.3", "page": 50}`; `chapter`/`page` optional). From `backend/`: `..\.venv\Scripts\python -m app.rag.evaluate`. It reports hit@k and MRR with no LLM calls; rerun it after changing chunking, the embedding model, `RAG_TOP_K` or `RAG_MIN_SIMILARITY`. Current baseline: hit@3 = 1.0, with or without the class filter. `RAG_MIN_SIMILARITY=0.68` sits between the weakest on-topic match (0.74) and the strongest off-topic one (0.65).

## Privacy note

Free tiers (notably Gemini's) may use submitted content for training. Syllabus excerpts and, later, exam questions are sent to these providers. A local-model provider can be added behind the same router if that's not acceptable.
