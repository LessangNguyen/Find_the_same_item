"""Logic tìm kiếm: tra sản phẩm, đoán danh mục tự động bằng bỏ phiếu có trọng số."""
from __future__ import annotations

import sqlite3
from collections import defaultdict

import numpy as np

from . import config, db
from .indexing import SearchIndex


def fetch_products(conn: sqlite3.Connection, ids: list[int]) -> dict[int, dict]:
    if not ids:
        return {}
    q = ",".join("?" * len(ids))
    rows = conn.execute(f"SELECT * FROM products WHERE id IN ({q})", [int(i) for i in ids]).fetchall()
    return {r["id"]: db.row_to_dict(r) for r in rows}


def predict_category(conn: sqlite3.Connection, index: SearchIndex, vec: np.ndarray,
                     n: int = config.AUTO_NEIGHBORS) -> dict:
    """Bỏ phiếu có trọng số (trọng số = cosine, cắt ở 0) từ n láng giềng gần nhất trên index 'all'."""
    ids, scores = index.search(vec, "all", n)
    prods = fetch_products(conn, [int(i) for i in ids])
    votes: dict[str, float] = defaultdict(float)
    for pid, s in zip(ids, scores):
        p = prods.get(int(pid))
        if p:
            votes[p["category"]] += max(float(s), 0.0)
    total = sum(votes.values())
    if total <= 0:
        raise LookupError("Không tìm thấy láng giềng nào")
    ranked = sorted(votes.items(), key=lambda kv: -kv[1])
    return {
        "category": ranked[0][0],
        "vote_ratio": round(ranked[0][1] / total, 4),
        "votes": [{"category": c, "ratio": round(v / total, 4)} for c, v in ranked[:5]],
        "neighbors": n,
    }


def search(conn: sqlite3.Connection, index: SearchIndex, vec: np.ndarray, category: str,
           top_k: int, exclude_id: int | None = None) -> list[dict]:
    extra = 1 if exclude_id is not None else 0
    ids, scores = index.search(vec, category, top_k + extra)
    prods = fetch_products(conn, [int(i) for i in ids])
    out = []
    for pid, s in zip(ids, scores):
        pid = int(pid)
        if pid == exclude_id or pid not in prods:
            continue
        out.append({**prods[pid], "score": round(float(s), 4)})
        if len(out) >= top_k:
            break
    return out
