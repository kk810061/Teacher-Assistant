"""Retrieval eval: hit@k against a hand-written question set (no LLM calls).

Eval file: data/eval/questions.jsonl, one JSON object per line:
    {"question": "What is 3NF?", "unit": "3", "page": 42}
`unit` and `page` are optional; a hit means a retrieved chunk matches every field given
(page matches if it falls inside the chunk's page range).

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
    if item.get("unit") is not None and str(item["unit"]) != hit.unit:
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
        hits = store.query(emb.embed_query(item["question"]), k)
        rank = next((i + 1 for i, h in enumerate(hits) if is_match(h, item)), None)
        if rank:
            hits_at_k += 1
            rr_sum += 1 / rank
        else:
            top = hits[0] if hits else None
            misses.append({
                "question": item["question"],
                "expected": {k2: item.get(k2) for k2 in ("unit", "page")},
                "top": f"unit {top.unit} pp.{top.page_start}-{top.page_end} sim={top.similarity}" if top else None,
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
    print(json.dumps(evaluate(items, args.k), indent=2))


if __name__ == "__main__":
    main()
