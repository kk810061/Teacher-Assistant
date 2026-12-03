"""Retrieval eval: hit@k against a hand-written question set (no LLM calls).

Eval file: data/eval/questions.jsonl, one JSON object per line:
    {"question": "What is a ray?", "grade": "6", "chapter": "2", "page": 15}
`chapter` and `page` are optional. A hit means a retrieved chunk matches every field
given (page matches if it falls inside the chunk's printed page range). `grade` is also
used as a retrieval filter, as the chat page does when a class is selected; add
"filter": false to search all classes instead.

Usage (from backend/):  python -m app.rag.evaluate [--k 5] [--file path]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from ..config import get_settings
from .embeddings import get_embedder
from .store import Hit, get_store


def is_match(hit: Hit, item: dict) -> bool:
    if item.get("grade") is not None and str(item["grade"]) != hit.grade:
        return False
    if item.get("chapter") is not None and str(item["chapter"]) != hit.chapter:
        return False
    page = item.get("page")
    if page is not None and not (hit.page_start <= int(page) <= hit.page_end):
        return False
    return True


def evaluate(items: list[dict], k: int) -> dict:
    store, emb = get_store(), get_embedder()
    hits_at_k = 0
    rr_sum = 0.0
    misses = []
    for item in items:
        grade = str(item["grade"]) if item.get("grade") and item.get("filter", True) else None
        hits = store.query(emb.embed_query(item["question"]), k, grade=grade)
        rank = next((i + 1 for i, h in enumerate(hits) if is_match(h, item)), None)
        if rank:
            hits_at_k += 1
            rr_sum += 1 / rank
        else:
            top = hits[0] if hits else None
            misses.append({
                "question": item["question"],
                "expected": {f: item.get(f) for f in ("grade", "chapter", "page")},
                "top": (f"class {top.grade} ch {top.chapter} {top.page_label} sim={top.similarity}"
                        if top else None),
            })
    n = len(items) or 1
    return {"n": len(items), "k": k, "hit_rate": round(hits_at_k / n, 3), "mrr": round(rr_sum / n, 3),
            "misses": misses}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--k", type=int, default=get_settings().rag_top_k)
    p.add_argument("--file", type=Path, default=get_settings().data_dir / "eval" / "questions.jsonl")
    args = p.parse_args()
    items = [json.loads(line) for line in args.file.read_text(encoding="utf-8").splitlines() if line.strip()]
    print(json.dumps(evaluate(items, args.k), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
