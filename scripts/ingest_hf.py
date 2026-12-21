"""Giai đoạn 1: tải dataset Hugging Face, làm sạch, lưu ảnh + thumbnail + SQLite.

Dùng:  python scripts/ingest_hf.py --limit 2000 [--reset]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tqdm import tqdm

from backend.app import config, db, imageio

PRIMARY = "ceyda/fashion-products-small"
FALLBACK = "ashraq/fashion-product-images-small"
# Cột bắt buộc để hệ thống chạy đủ chức năng (xem DECISIONS.md)
REQUIRED = {"id", "subCategory", "articleType", "baseColour", "productDisplayName", "gender"}


def pick_dataset(name: str | None):
    from datasets import Image, load_dataset, load_dataset_builder

    for n in ([name] if name else [PRIMARY, FALLBACK]):
        cols = set(load_dataset_builder(n).info.features)  # đọc schema thật, chưa tải ảnh
        print(f"[schema] {n}: {sorted(cols)}")
        if name or REQUIRED <= cols:
            ds = load_dataset(n, split="train")
            print(f"[schema] dùng {n}: {len(ds)} dòng")
            return n, ds.cast_column("image", Image(decode=False))
        print(f"[schema] {n} thiếu cột {sorted(REQUIRED - cols)} -> thử dataset dự phòng")
    raise SystemExit("Không có dataset phù hợp")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="0 = toàn bộ")
    ap.add_argument("--dataset", default=None)
    ap.add_argument("--reset", action="store_true", help="xoá DB và ảnh cũ trước khi nạp")
    args = ap.parse_args()

    if args.reset and config.DB_PATH.exists():
        config.DB_PATH.unlink()
    config.IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    config.THUMBS_DIR.mkdir(parents=True, exist_ok=True)
    conn = db.connect(config.DB_PATH)

    name, ds = pick_dataset(args.dataset)
    n = len(ds) if not args.limit else min(args.limit, len(ds))
    stats = {"ok": 0, "broken": 0, "missing_label": 0, "duplicate": 0, "exists": 0}
    seen = {r[0] for r in conn.execute("SELECT hash FROM products")}
    seen_ids = {r[0] for r in conn.execute("SELECT id FROM products")}

    for i in tqdm(range(n), desc="ingest"):
        row = ds[i]
        if not row.get("subCategory") or not row.get("articleType") or row.get("id") is None:
            stats["missing_label"] += 1
            continue
        pid = int(row["id"])
        if pid in seen_ids:
            stats["exists"] += 1
            continue
        try:
            raw = row["image"]["bytes"]
            img = imageio.load_image(raw)
            if min(img.size) < 32:
                raise imageio.ImageError("ảnh quá nhỏ")
        except Exception:
            stats["broken"] += 1
            continue
        h = imageio.pixel_hash(img)
        if h in seen:
            stats["duplicate"] += 1
            continue
        seen.add(h)
        seen_ids.add(pid)
        img = imageio.limit_size(img)
        rel_img, rel_th = f"images/{pid}.jpg", f"thumbs/{pid}.jpg"
        img.save(config.DATA_DIR / rel_img, quality=92)
        imageio.make_thumb(img).save(config.DATA_DIR / rel_th, quality=85)
        year = row.get("year")
        conn.execute(
            "INSERT INTO products (id,name,gender,master_category,sub_category,category,article_type,"
            "colour,season,year,usage,image_path,thumb_path,hash,source) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (pid, row.get("productDisplayName"), row.get("gender"), row.get("masterCategory"),
             row["subCategory"], row["subCategory"], row["articleType"], row.get("baseColour"),
             row.get("season"), int(year) if year == year and year is not None else None,
             row.get("usage"), rel_img, rel_th, h, name))
        stats["ok"] += 1
        if stats["ok"] % 500 == 0:
            conn.commit()
    conn.commit()
    cats = db.recompute_categories(conn, config.MIN_CATEGORY_SIZE)
    print("[kết quả]", stats)
    print("[danh mục]", cats)
    print("[tổng]", conn.execute("SELECT COUNT(*) FROM products").fetchone()[0])


if __name__ == "__main__":
    main()
