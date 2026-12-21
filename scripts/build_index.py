"""Giai đoạn 2b: tạo FAISS index (mỗi danh mục + all) từ embedding đã tính.

Dùng:  python scripts/build_index.py --model siglip2
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np

from backend.app import config, db
from backend.app.indexing import build_indexes


def main(model: str) -> None:
    z = np.load(config.emb_dir(model) / "all.npz")
    ids, emb = z["ids"], z["emb"]
    conn = db.connect(config.DB_PATH)
    cat = {r["id"]: r["category"] for r in conn.execute("SELECT id, category FROM products")}
    cats = [cat[int(i)] for i in ids]
    meta = build_indexes(emb, ids, cats, config.index_dir(model))
    print(f"[index] {model}: {meta['total']} vector, {len(meta['categories'])} danh mục")
    print(meta["categories"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=config.EMBEDDER, choices=list(config.MODELS))
    main(ap.parse_args().model)
