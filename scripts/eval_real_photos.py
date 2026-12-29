"""Đánh giá ảnh chụp thật trong data/real_photos/ (bạn tự thêm ảnh). Thư mục trống -> bỏ qua, không lỗi.

Dùng:  python scripts/eval_real_photos.py [--top-k 10] [--list-types]
Nhãn: thư mục con = articleType, hoặc labels.csv (filename,article_type). Ảnh không nhãn chỉ xuất kết quả để xem.
So sánh 2 cách: không xoá nền / xoá nền (rembg). Kết quả: artifacts/real_photos/report.json + ảnh montage.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
from PIL import Image, ImageDraw

from backend.app import bgremove, config, db, imageio, search as svc
from backend.app.indexing import SearchIndex

REAL = config.DATA_DIR / "real_photos"
OUT = config.ARTIFACTS_DIR / "real_photos"
EXT = {".jpg", ".jpeg", ".png", ".webp"}


def collect() -> list[tuple[Path, str | None]]:
    labels = {}
    csvf = REAL / "labels.csv"
    if csvf.exists():
        with open(csvf, encoding="utf-8-sig", newline="") as fh:
            for r in csv.DictReader(fh):
                labels[r["filename"].strip()] = (r.get("article_type") or "").strip() or None
    items = []
    for p in sorted(REAL.rglob("*")):
        if p.suffix.lower() in EXT and p.is_file():
            rel = p.relative_to(REAL)
            lab = labels.get(rel.as_posix()) or labels.get(p.name)
            if lab is None and len(rel.parts) > 1:
                lab = rel.parts[0]
            items.append((p, lab))
    return items


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--top-k", type=int, default=10)
    ap.add_argument("--list-types", action="store_true")
    a = ap.parse_args()
    REAL.mkdir(parents=True, exist_ok=True)
    conn = db.connect(config.DB_PATH)
    if a.list_types:
        for r in conn.execute("SELECT article_type, COUNT(*) c FROM products GROUP BY 1 ORDER BY 2 DESC"):
            print(f"{r[0]} ({r[1]})")
        return
    items = collect()
    if not items:
        print(f"[real_photos] Chưa có ảnh trong {REAL}. Thêm ảnh rồi chạy lại. Bỏ qua.")
        return

    from backend.app.embedder import Embedder
    emb, index = Embedder(config.EMBEDDER), SearchIndex()
    types = {r["id"]: r["article_type"] for r in conn.execute("SELECT id, article_type FROM products")}
    cat_of_type: dict[str, str] = {}
    for r in conn.execute("SELECT article_type, category, COUNT(*) c FROM products GROUP BY 1,2 ORDER BY c"):
        cat_of_type[r[0]] = r[1]
    known = set(cat_of_type)
    OUT.mkdir(parents=True, exist_ok=True)
    arms = {"khong_xoa_nen": False, "xoa_nen": True}
    if not bgremove.available():
        arms.pop("xoa_nen")
        print("[real_photos] rembg chưa cài -> bỏ qua cách xoá nền")
    stats = {k: {"p5": [], "p10": [], "cat_ok": [], "auto_p10": []} for k in arms}
    per_photo = []
    for path, lab in items:
        try:
            img = imageio.load_image(path.read_bytes())
        except Exception as e:  # noqa: BLE001
            print(f"[bỏ qua] {path.name}: {e}")
            continue
        if lab is not None and lab not in known:
            print(f"[cảnh báo] nhãn '{lab}' của {path.name} không có trong kho -> coi như không nhãn")
            lab = None
        rec = {"file": str(path.relative_to(REAL)), "label": lab}
        rows = []
        for name, rm in arms.items():
            q = bgremove.remove_background(img) if rm else img
            v = emb.embed_image(q)
            ids, _ = index.search(v, "all", a.top_k)
            tl = [types[int(i)] for i in ids]
            auto = svc.predict_category(conn, index, v)
            ares = svc.search(conn, index, v, auto["category"], a.top_k)
            rec[name] = {"top_types": tl, "auto_category": auto["category"], "vote_ratio": auto["vote_ratio"]}
            if lab:
                s = stats[name]
                s["p5"].append(sum(t == lab for t in tl[:5]) / 5)
                s["p10"].append(sum(t == lab for t in tl[:10]) / min(10, a.top_k))
                s["cat_ok"].append(auto["category"] == cat_of_type[lab])
                s["auto_p10"].append(sum(r["article_type"] == lab for r in ares[:10]) / min(10, len(ares) or 1))
            rows.append((name, q, [int(i) for i in ids[:6]]))
        per_photo.append(rec)
        S = 120
        sheet = Image.new("RGB", (S * 7, (S + 16) * len(rows)), "white")
        d = ImageDraw.Draw(sheet)
        for ri, (name, q, top) in enumerate(rows):
            y = ri * (S + 16)
            qq = q.copy(); qq.thumbnail((S - 4, S - 4)); sheet.paste(qq, (2, y + 2))
            d.text((2, y + S), f"query ({name})", fill="black")
            for ci, pid in enumerate(top, 1):
                im = Image.open(config.DATA_DIR / f"images/{pid}.jpg").convert("RGB"); im.thumbnail((S - 4, S - 4))
                ok = lab and types[pid] == lab
                d.rectangle([ci * S, y, ci * S + S - 2, y + S - 2], outline=("green" if ok else ("red" if lab else "gray")), width=3)
                sheet.paste(im, (ci * S + 3, y + 3)); d.text((ci * S + 2, y + S), types[pid][:18], fill="black")
        sheet.save(OUT / f"{path.stem}.jpg", quality=88)

    summary = {}
    for name, s in stats.items():
        if s["p5"]:
            summary[name] = {"n_labeled": len(s["p5"]), "P@5": float(np.mean(s["p5"])), "P@10": float(np.mean(s["p10"])),
                             "auto_category_accuracy": float(np.mean(s["cat_ok"])), "auto_mode_P@10": float(np.mean(s["auto_p10"]))}
    (OUT / "report.json").write_text(json.dumps({"summary": summary, "photos": per_photo}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[real_photos] {len(per_photo)} ảnh, {len(next(iter(stats.values()))['p5'])} ảnh có nhãn. Ảnh kết quả: {OUT}")
    for k, v in summary.items():
        print(k, json.dumps(v, ensure_ascii=False))
    if not summary:
        print("Không có ảnh nào có nhãn hợp lệ nên không tính điểm (xem ảnh montage để đánh giá bằng mắt).")


if __name__ == "__main__":
    main()
