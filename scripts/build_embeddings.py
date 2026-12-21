"""Giai đoạn 2a: tính embedding cho toàn bộ kho, có checkpoint theo chunk (chạy tiếp được).

Dùng:  python scripts/build_embeddings.py --model siglip2 [--limit N]
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
from PIL import Image
from tqdm import tqdm

from backend.app import config, db
from backend.app.embedder import Embedder

CHUNK = 1024


def load_products(limit: int = 0):
    conn = db.connect(config.DB_PATH)
    rows = conn.execute("SELECT id, category, image_path FROM products ORDER BY id").fetchall()
    return rows[:limit] if limit else rows


def build(model_key: str, limit: int = 0, embedder: Embedder | None = None):
    rows = load_products(limit)
    out = config.emb_dir(model_key)
    out.mkdir(parents=True, exist_ok=True)
    emb = embedder or Embedder(model_key)
    print(f"[embed] model={model_key} device={emb.device} dim={emb.dim} sản phẩm={len(rows)}")
    t0 = time.time()
    for k, start in enumerate(tqdm(range(0, len(rows), CHUNK), desc=f"embed {model_key}")):
        part = rows[start:start + CHUNK]
        ids = np.array([r["id"] for r in part], dtype="int64")
        f = out / f"chunk_{k:05d}.npz"
        if f.exists():  # checkpoint: bỏ qua nếu đúng cùng danh sách id
            z = np.load(f)
            if np.array_equal(z["ids"], ids):
                continue
        imgs = []
        for r in part:
            with Image.open(config.DATA_DIR / r["image_path"]) as im:
                imgs.append(im.convert("RGB"))
        vecs = emb.embed_images(imgs)
        np.savez(f.with_suffix(".tmp.npz"), ids=ids, emb=vecs)
        f.with_suffix(".tmp.npz").replace(f)
    # gộp
    all_ids, all_emb = [], []
    for k in range((len(rows) + CHUNK - 1) // CHUNK):
        z = np.load(out / f"chunk_{k:05d}.npz")
        all_ids.append(z["ids"])
        all_emb.append(z["emb"])
    ids = np.concatenate(all_ids)
    mat = np.concatenate(all_emb)
    np.savez(out / "all.npz", ids=ids, emb=mat)
    print(f"[embed] xong {len(ids)} vector, {time.time() - t0:.0f}s, batch cuối={emb.batch_size}")
    return ids, mat


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=config.EMBEDDER, choices=list(config.MODELS))
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    build(a.model, a.limit)
