# Exam & Syllabus Assistant

Two independent tools on free LLM APIs:

1. **Teacher chat** (done): one chat for teachers over the preloaded Maths textbooks (NCERT Ganita Prakash, Classes 6–8). Depending on the message it explains a doubt or writes new questions (practice, MCQ, case-study, tests) in the textbook's style, with class/chapter/section/page citations. Pick the class and chapter in the sidebar (on phones, open it with the arrow at the top left).
2. **Question Paper generator** (next): photos of question pages → formatted Word paper from your template.

Stack: Streamlit app (runs the backend code in-process; an optional FastAPI server exposes the same features over HTTP), local `sentence-transformers` embeddings, Chroma vector DB, LLM calls through a fallback router over Gemini → Groq → OpenRouter free tiers.

## Setup

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt   # pinned; uses CPU-only PyTorch
copy .env.example .env   # then add at least one API key
```

Free keys: [Gemini](https://aistudio.google.com/apikey), [Groq](https://console.groq.com/keys), [OpenRouter](https://openrouter.ai/keys). Providers without a key are skipped. Gemini tries `gemini-3.5-flash-lite` (fast; 500 requests/day on the free tier), then `gemini-4-hydrogen` (20/day), then `gemini-3.8-flash` (free-tier limits and overload are per model) (`gemini-2.5-flash` was shut down on 2026-12-01).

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

Chroma runs inside the backend process (no server to install). Its files are in `backend/data/chroma/` (~18 MB for the three classes). It is committed to git so the deployed app can use it, and is fully rebuildable from the PDFs with `ingest --reset`.

## Run locally

```powershell
.venv\Scripts\streamlit run frontend/Home.py
```

That's all: the chat code, the vector database and the embedding model run inside the Streamlit process, reading the key from `.env`.

Optional HTTP API (for a separate frontend later): `cd backend; ..\.venv\Scripts\uvicorn app.main:app --reload` (docs at http://127.0.0.1:8000/docs). To make the Streamlit app use it instead of running in-process, set the environment variable `BACKEND_URL=http://127.0.0.1:8000` before starting Streamlit.

## Deploy on Streamlit Community Cloud (free)

What gets deployed: the code plus the prebuilt database in `backend/data/chroma/` (committed, ~18 MB). The textbook PDFs are **not** needed and stay out of git. The embedding model (~130 MB) downloads on first start.

1. **Rebuild and commit the database** whenever the books change: `ingest --reset` (above), then commit `backend/data/chroma/`. Keep `chromadb` pinned in `requirements.txt`: the database must be opened by the version that built it.
2. **Push to a private GitHub repository.** The database contains the textbook text, so keep the repo private.
3. At [share.streamlit.io](https://share.streamlit.io), sign in with GitHub, choose **Create app** and deploy from GitHub:
   - Repository / branch: your repo and branch
   - Main file path: `frontend/Home.py`
   - **Advanced settings**: Python version **3.11** (what the pins were tested with), and **Secrets**:
     ```toml
     GEMINI_API_KEY = "your-key"
     ```
4. Deploy. The first build installs PyTorch and the rest, and takes several minutes.
5. **Restrict access**: in the app's **Settings → Sharing**, choose "Only specific people can view this app" and invite viewers by email (the free plan allows one private app).

What to expect: the app sleeps after 12 hours without visitors and wakes on the next visit (the first answer is slow while the embedding model loads). All users share one Gemini key, so heavy use hits free-tier rate limits sooner; the app then falls back to the next model.

## Tests and retrieval eval

```powershell
.venv\Scripts\python -m pytest
```

`backend/data/eval/questions.jsonl` holds 20 student-style questions across the three classes (`{"question": "...", "grade": "7", "chapter": "2.3", "page": 50}`; `chapter`/`page` optional). From `backend/`: `..\.venv\Scripts\python -m app.rag.evaluate`. It reports hit@k and MRR with no LLM calls; rerun it after changing chunking, the embedding model, `RAG_TOP_K` or `RAG_MIN_SIMILARITY`. Current baseline: hit@3 = 1.0, with or without the class filter. Relevance check (used when no chapter is chosen): a question is answered if its best match scores at least `RAG_MIN_SIMILARITY=0.70`, or at least `RAG_TERM_MIN_SIMILARITY=0.55` when it names a maths term (`backend/app/rag/topic_terms.py`: common school-maths words plus words from the books' chapter and section titles). Very short questions such as "What is a ray?" score only ~0.58–0.70, overlapping off-topic ones, so the maths-term check is what separates them: on 30 short maths and 30 off-topic test questions it accepts all of the first and none of the second.

## Privacy note

Free tiers (notably Gemini's) may use submitted content for training. Syllabus excerpts and, later, exam questions are sent to these providers. A local-model provider can be added behind the same router if that's not acceptable.
