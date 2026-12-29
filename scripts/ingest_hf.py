"""Giai đoạn 1: nạp dữ liệu.

- ẢNH (và gender/masterCategory/subCategory): `ceyda/fashion-products-small`
- articleType, baseColour, productDisplayName (+ season, year, usage): `ashraq/fashion-product-images-small`,
  ghép theo `id` (ép cả hai về int). Bản ghi không ghép được bị bỏ; không tự bịa metadata.
- Loại: ảnh hỏng, thiếu nhãn, ảnh trùng (hash điểm ảnh), bản ghi mà subCategory hai nguồn mâu thuẫn.

Dùng:  python scripts/ingest_hf.py [--limit N] [--reset]
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tqdm import tqdm

from backend.app import config, db, imageio

IMG_DS = "ceyda/fashion-products-small"
META_DS = "ashraq/fashion-product-images-small"


def nz(v):
    return None if v is None or (isinstance(v, float) and v != v) or str(v).strip() == "" else v


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="0 = toàn bộ")
    ap.add_argument("--reset", action="store_true", help="xoá DB, ảnh, thumbnail cũ")
    args = ap.parse_args()

    from datasets import Image, load_dataset

    if args.reset:
        if config.DB_PATH.exists():
            config.DB_PATH.unlink()
        for d in (config.IMAGES_DIR, config.THUMBS_DIR):
            if d.exists():
                shutil.rmtree(d)
    config.IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    config.THUMBS_DIR.mkdir(parents=True, exist_ok=True)
    conn = db.connect(config.DB_PATH)

    imgs = load_dataset(IMG_DS, split="train")
    print(f"[schema] {IMG_DS}: {imgs.column_names} ({len(imgs)} dòng)")
    meta_ds = load_dataset(META_DS, split="train").remove_columns("image")
    print(f"[schema] {META_DS}: {meta_ds.column_names} ({len(meta_ds)} dòng)")
    meta = {}
    for r in meta_ds:
        meta[int(r["id"])] = r
    imgs = imgs.cast_column("image", Image(decode=False))

    n = len(imgs) if not args.limit else min(args.limit, len(imgs))
    st = {"tổng ảnh đọc": n, "ghép được theo id": 0, "không ghép được (bỏ)": 0, "thiếu nhãn (bỏ)": 0,
          "subCategory mâu thuẫn (bỏ)": 0, "ảnh hỏng (bỏ)": 0, "trùng (bỏ)": 0, "đã lưu": 0}
    seen = {r[0]: r[1] for r in conn.execute("SELECT hash, id FROM products")}
    seen_ids = {r[0] for r in conn.execute("SELECT id FROM products")}

    for i in tqdm(range(n), desc="ingest"):
        row = imgs[i]
        try:
            pid = int(row["id"])  # ceyda: string -> int
        except (TypeError, ValueError):
            st["không ghép được (bỏ)"] += 1
            continue
        m = meta.get(pid)
        if m is None:
            st["không ghép được (bỏ)"] += 1
            conn.execute("INSERT INTO removed VALUES (?,?,?)", (str(pid), "no_metadata_match", None))
            continue
        st["ghép được theo id"] += 1
        if not (nz(row.get("subCategory")) and nz(m.get("articleType")) and nz(m.get("productDisplayName"))):
            st["thiếu nhãn (bỏ)"] += 1
            continue
        if row["subCategory"] != m["subCategory"]:
            st["subCategory mâu thuẫn (bỏ)"] += 1
            conn.execute("INSERT INTO removed VALUES (?,?,?)", (str(pid), "subcategory_conflict", None))
            continue
        if pid in seen_ids:
            continue
        try:
            img = imageio.load_image(row["image"]["bytes"])
            if min(img.size) < 32:
                raise imageio.ImageError("ảnh quá nhỏ")
        except Exception:
            st["ảnh hỏng (bỏ)"] += 1
            conn.execute("INSERT INTO removed VALUES (?,?,?)", (str(pid), "broken_image", None))
            continue
        h = imageio.pixel_hash(img)
        if h in seen:
            st["trùng (bỏ)"] += 1
            conn.execute("INSERT INTO removed VALUES (?,?,?)", (str(pid), "duplicate", seen[h]))
            continue
        seen[h] = pid
        seen_ids.add(pid)
        img = imageio.limit_size(img)
        ph = imageio.dhash(img)
        rel_img, rel_th = f"images/{pid}.jpg", f"thumbs/{pid}.jpg"
        img.save(config.DATA_DIR / rel_img, quality=92)
        imageio.make_thumb(img).save(config.DATA_DIR / rel_th, quality=85)
        year = nz(m.get("year"))
        conn.execute(
            "INSERT INTO products (id,name,gender,master_category,sub_category,category,article_type,"
            "colour,season,year,usage,image_path,thumb_path,hash,source,phash) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (pid, m["productDisplayName"], nz(row.get("gender")), nz(row.get("masterCategory")),
             row["subCategory"], row["subCategory"], m["articleType"], nz(m.get("baseColour")),
             nz(m.get("season")), int(year) if year is not None else None, nz(m.get("usage")),
             rel_img, rel_th, h, f"{IMG_DS}+{META_DS}", ph))
        st["đã lưu"] += 1
        if st["đã lưu"] % 500 == 0:
            conn.commit()
    conn.commit()
    cats = db.recompute_categories(conn, config.MIN_CATEGORY_SIZE)
    total = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    print("[kết quả]", json.dumps(st, ensure_ascii=False))
    print("[danh mục]", cats)
    print("[tổng]", total)
    (config.DATA_DIR / "ingest_report.json").write_text(
        json.dumps({"stats": st, "categories": cats, "total": total}, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
