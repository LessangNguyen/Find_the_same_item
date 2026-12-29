"""Thêm sản phẩm của riêng bạn từ một thư mục ảnh + file CSV.

CSV (UTF-8, có header). Cột bắt buộc: filename, category. Cột tuỳ chọn:
  id, name, article_type, colour, gender, season, year, usage
`filename` là tên file (hoặc đường dẫn tương đối) trong thư mục ảnh.
Nếu không có cột article_type thì dùng category.

Ví dụ:
  python scripts/ingest_folder.py --images my_photos --csv my_products.csv --rebuild
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app import config, db, imageio


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--images", required=True, type=Path)
    ap.add_argument("--csv", required=True, type=Path)
    ap.add_argument("--rebuild", action="store_true", help="tính embedding + build lại index sau khi nạp")
    ap.add_argument("--model", default=config.EMBEDDER, choices=list(config.MODELS))
    a = ap.parse_args()

    config.IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    config.THUMBS_DIR.mkdir(parents=True, exist_ok=True)
    conn = db.connect(config.DB_PATH)
    seen = {r[0] for r in conn.execute("SELECT hash FROM products")}
    next_id = (conn.execute("SELECT COALESCE(MAX(id), 0) FROM products").fetchone()[0]) + 1
    stats = {"ok": 0, "broken": 0, "missing": 0, "duplicate": 0}

    with open(a.csv, encoding="utf-8-sig", newline="") as fh:
        rd = csv.DictReader(fh)
        if not rd.fieldnames or not {"filename", "category"} <= set(rd.fieldnames):
            raise SystemExit("CSV cần tối thiểu 2 cột: filename, category")
        for row in rd:
            cat = (row.get("category") or "").strip()
            path = a.images / row["filename"].strip()
            if not cat:
                stats["missing"] += 1
                continue
            try:
                img = imageio.load_image(path.read_bytes())
            except Exception as e:
                print(f"[bỏ qua] {path}: {e}")
                stats["broken"] += 1
                continue
            h = imageio.pixel_hash(img)
            if h in seen:
                stats["duplicate"] += 1
                continue
            seen.add(h)
            pid = int(row["id"]) if row.get("id") else next_id
            next_id = max(next_id, pid) + 1
            img = imageio.limit_size(img)
            img.save(config.IMAGES_DIR / f"{pid}.jpg", quality=92)
            imageio.make_thumb(img).save(config.THUMBS_DIR / f"{pid}.jpg", quality=85)
            conn.execute(
                "INSERT INTO products (id,name,gender,master_category,sub_category,category,article_type,colour,"
                "season,year,usage,image_path,thumb_path,hash,source,phash) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (pid, row.get("name") or path.stem, row.get("gender"), None, cat, cat,
                 row.get("article_type") or cat, row.get("colour"), row.get("season"),
                 int(row["year"]) if (row.get("year") or "").isdigit() else None, row.get("usage"),
                 f"images/{pid}.jpg", f"thumbs/{pid}.jpg", h, "folder", imageio.dhash(img)))
            stats["ok"] += 1
    conn.commit()
    # Không gộp lại danh mục nhỏ vào Others cho dữ liệu tự thêm (giữ nguyên danh mục bạn đặt)
    conn.execute("UPDATE products SET category = sub_category WHERE source='folder'")
    conn.commit()
    print("[kết quả]", stats)
    if a.rebuild:
        import build_embeddings
        import build_index
        build_embeddings.build(a.model)
        build_index.main(a.model)


if __name__ == "__main__":
    main()
