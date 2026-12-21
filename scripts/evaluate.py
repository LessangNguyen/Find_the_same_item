"""Giai đoạn 3: đánh giá model. Đúng = cùng articleType. Index tìm kiếm: 'all' (FAISS IndexFlatIP).

Dùng:
  python scripts/evaluate.py --model siglip2        # đo 1 model, lưu artifacts/eval/<model>.json
  python scripts/evaluate.py --report               # tổng hợp -> EVALUATION.md, ảnh ví dụ, ghi .env
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import faiss
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance

from backend.app import config, db
from backend.app.embedder import Embedder

SEED = 42
N_QUERY = 1000
EVAL_DIR = config.ARTIFACTS_DIR / "eval"
ROOT = config.ROOT


def load_meta():
    conn = db.connect(config.DB_PATH)
    rows = conn.execute("SELECT id, category, article_type, name, image_path FROM products").fetchall()
    return {r["id"]: dict(r) for r in rows}


def pick_queries(meta: dict, ids: np.ndarray, n: int, seed: int) -> np.ndarray:
    """Chọn n vị trí, phân tầng theo danh mục (tỷ lệ theo kích thước, mỗi nhóm tối thiểu 1)."""
    rng = random.Random(seed)
    groups: dict[str, list[int]] = {}
    for pos, pid in enumerate(ids):
        groups.setdefault(meta[int(pid)]["category"], []).append(pos)
    total = len(ids)
    chosen: list[int] = []
    for c in sorted(groups):
        g = groups[c]
        q = min(len(g), max(1, round(n * len(g) / total)))
        chosen += rng.sample(g, q)
    rng.shuffle(chosen)
    if len(chosen) > n:
        chosen = chosen[:n]
    while len(chosen) < n:  # bù cho đủ n
        p = rng.randrange(total)
        if p not in chosen:
            chosen.append(p)
    return np.array(chosen)


def metrics(ranked_types: list[list[str]], q_types: list[str], type_count: dict[str, int]) -> dict:
    """ranked_types: articleType của 10 kết quả (đã loại chính query)."""
    p5, p10, ap = [], [], []
    for res, qt in zip(ranked_types, q_types):
        rel = [t == qt for t in res[:10]]
        p5.append(sum(rel[:5]) / 5)
        p10.append(sum(rel[:10]) / 10)
        hits, s = 0, 0.0
        for k, r in enumerate(rel, 1):
            if r:
                hits += 1
                s += hits / k
        R = type_count[qt] - 1  # số ảnh liên quan trong kho (trừ chính query)
        ap.append(s / min(10, R) if R > 0 else 0.0)
    return {"P@5": float(np.mean(p5)), "P@10": float(np.mean(p10)), "mAP@10": float(np.mean(ap))}


def faiss_all(model: str):
    d = config.index_dir(model)
    return faiss.read_index(str(d / "all.faiss")), np.load(d / "all.ids.npy")


def run_search(index, ids, qvecs, query_pids, meta):
    """Tìm top 11 rồi loại chính ảnh query -> articleType của 10 kết quả."""
    _, pos = index.search(np.ascontiguousarray(qvecs), 11)
    out = []
    for row, qp in zip(pos, query_pids):
        res = [int(ids[p]) for p in row if int(ids[p]) != int(qp)][:10]
        out.append(res)
    return out


def transform(img: Image.Image, kind: str, rng: random.Random) -> Image.Image:
    w, h = img.size
    if kind == "crop":  # cắt ngẫu nhiên giữ 60-85% mỗi cạnh
        cw, ch = int(w * rng.uniform(0.6, 0.85)), int(h * rng.uniform(0.6, 0.85))
        x, y = rng.randint(0, w - cw), rng.randint(0, h - ch)
        return img.crop((x, y, x + cw, y + ch))
    if kind == "brightness":
        return ImageEnhance.Brightness(img).enhance(rng.choice([rng.uniform(0.5, 0.75), rng.uniform(1.3, 1.6)]))
    if kind == "rotate":
        return img.rotate(rng.uniform(-15, 15), resample=Image.BICUBIC, expand=False, fillcolor=(255, 255, 255))
    return img


def evaluate(model: str) -> dict:
    meta = load_meta()
    index, ids = faiss_all(model)
    z = np.load(config.emb_dir(model) / "all.npz")
    assert np.array_equal(z["ids"], ids)
    emb = z["emb"]
    qpos = pick_queries(meta, ids, N_QUERY, SEED)
    qpids = ids[qpos]
    q_types = [meta[int(p)]["article_type"] for p in qpids]
    type_count: dict[str, int] = {}
    for m in meta.values():
        type_count[m["article_type"]] = type_count.get(m["article_type"], 0) + 1

    def types_of(res):
        return [[meta[p]["article_type"] for p in r] for r in res]

    res = run_search(index, ids, emb[qpos], qpids, meta)
    clean = metrics(types_of(res), q_types, type_count)
    print(model, "clean", clean)

    embedder = Embedder(model)
    rng = random.Random(SEED)
    robust = {}
    for kind in ["crop", "brightness", "rotate"]:
        imgs = []
        for p in qpids:
            with Image.open(config.DATA_DIR / meta[int(p)]["image_path"]) as im:
                imgs.append(transform(im.convert("RGB"), kind, rng))
        qv = embedder.embed_images(imgs)
        robust[kind] = metrics(types_of(run_search(index, ids, qv, qpids, meta)), q_types, type_count)
        print(model, kind, robust[kind])

    # độ trễ: 1 ảnh -> embed -> FAISS (tìm trên 'all'), trung bình trên 100 query, sau khi warm-up
    lat_e, lat_s = [], []
    sample = [Image.open(config.DATA_DIR / meta[int(p)]["image_path"]).convert("RGB") for p in qpids[:110]]
    for i, im in enumerate(sample):
        t0 = time.perf_counter()
        v = embedder.embed_image(im)
        t1 = time.perf_counter()
        index.search(v.reshape(1, -1), 11)
        t2 = time.perf_counter()
        if i >= 10:
            lat_e.append((t1 - t0) * 1000)
            lat_s.append((t2 - t1) * 1000)
    out = {
        "model": model, "hf_name": config.MODELS[model], "device": embedder.device,
        "gallery": int(len(ids)), "queries": int(len(qpos)), "dim": embedder.dim,
        "clean": clean, "robust": robust,
        "latency_ms": {"embed": float(np.mean(lat_e)), "faiss_search": float(np.mean(lat_s)),
                       "total": float(np.mean(lat_e) + np.mean(lat_s))},
        "n_article_types": len(type_count),
    }
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    (EVAL_DIR / f"{model}.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out


# ------------------------------------------------------------------ báo cáo
def _example_sheet(model: str, meta, want_correct: bool, path: Path, n_rows: int = 4):
    index, ids = faiss_all(model)
    emb = np.load(config.emb_dir(model) / "all.npz")["emb"]
    qpos = pick_queries(meta, ids, N_QUERY, SEED)
    rng = random.Random(7)
    rng.shuffle(qpos := list(qpos))
    rows = []
    for p in qpos:
        qp = int(ids[p])
        res = run_search(index, ids, emb[p:p + 1], [qp], meta)[0][:5]
        n_ok = sum(meta[r]["article_type"] == meta[qp]["article_type"] for r in res)
        if (want_correct and n_ok == 5) or (not want_correct and n_ok <= 1):
            rows.append((qp, res))
        if len(rows) == n_rows:
            break
    S = 150
    sheet = Image.new("RGB", (S * 6 + 10, (S + 24) * len(rows)), "white")
    d = ImageDraw.Draw(sheet)
    for r, (qp, res) in enumerate(rows):
        y = r * (S + 24)
        for c, pid in enumerate([qp] + res):
            im = Image.open(config.DATA_DIR / meta[pid]["image_path"]).convert("RGB")
            im.thumbnail((S - 8, S - 8))
            x = c * S + (10 if c else 0)
            if c:
                x += 0
            col = "blue" if c == 0 else ("green" if meta[pid]["article_type"] == meta[qp]["article_type"] else "red")
            d.rectangle([x, y, x + S - 4, y + S - 4], outline=col, width=4)
            sheet.paste(im, (x + 4, y + 4))
            d.text((x + 2, y + S), ("QUERY: " if c == 0 else "") + meta[pid]["article_type"][:22], fill="black")
    sheet.save(path, quality=90)
    return len(rows)


def report():
    meta = load_meta()
    results = {m: json.loads((EVAL_DIR / f"{m}.json").read_text()) for m in config.MODELS
               if (EVAL_DIR / f"{m}.json").exists()}
    best = max(results, key=lambda m: results[m]["clean"]["mAP@10"])
    docs = ROOT / "docs"
    docs.mkdir(exist_ok=True)
    n_good = _example_sheet(best, meta, True, docs / "eval_examples_correct.jpg")
    n_bad = _example_sheet(best, meta, False, docs / "eval_examples_wrong.jpg")
    r0 = next(iter(results.values()))
    L = ["# EVALUATION", "",
         f"- Kho ảnh: **{r0['gallery']}** sản phẩm (đã làm sạch), {r0['n_article_types']} articleType.",
         f"- Query: **{r0['queries']}** ảnh, seed={SEED}, phân tầng theo danh mục (subCategory gộp).",
         "- Tìm trên index `all` (FAISS IndexFlatIP, cosine), loại chính ảnh query khỏi kết quả.",
         "- Đúng = cùng `articleType` (nhãn mịn hơn nhãn danh mục dùng để lọc).",
         "- mAP@10: AP chuẩn hoá bằng min(10, số ảnh liên quan trong kho).",
         f"- Thiết bị: {r0['device']} (GPU, fp16 trên CUDA). Số liệu dưới đây là số đo thật từ `scripts/evaluate.py`.",
         "", "## Kết quả trên query sạch", "",
         "| Model | Dim | P@5 | P@10 | mAP@10 | Embed (ms/ảnh) | FAISS (ms) | Tổng (ms) |", "|---|---|---|---|---|---|---|---|"]
    for m, r in results.items():
        c, l = r["clean"], r["latency_ms"]
        L.append(f"| {r['hf_name']} | {r['dim']} | {c['P@5']:.3f} | {c['P@10']:.3f} | {c['mAP@10']:.3f} | "
                 f"{l['embed']:.1f} | {l['faiss_search']:.2f} | {l['total']:.1f} |")
    L += ["", "## Độ bền (query bị biến đổi)", "",
          "Cắt ngẫu nhiên giữ 60–85% mỗi cạnh; đổi độ sáng (×0.5–0.75 hoặc ×1.3–1.6); xoay ±15°.", "",
          "| Model | Biến đổi | P@5 | P@10 | mAP@10 |", "|---|---|---|---|---|"]
    for m, r in results.items():
        L.append(f"| {r['hf_name']} | không (gốc) | {r['clean']['P@5']:.3f} | {r['clean']['P@10']:.3f} | {r['clean']['mAP@10']:.3f} |")
        for k, name in [("crop", "cắt ngẫu nhiên"), ("brightness", "đổi độ sáng"), ("rotate", "xoay nhẹ")]:
            v = r["robust"][k]
            L.append(f"| {r['hf_name']} | {name} | {v['P@5']:.3f} | {v['P@10']:.3f} | {v['mAP@10']:.3f} |")
    L += ["", f"## Model được chọn: `{best}` ({config.MODELS[best]})", "",
          "Chọn theo mAP@10 trên query sạch. Ghi vào `.env` (`EMBEDDER=...`), có thể đổi bất cứ lúc nào",
          "(cần build lại embedding + index cho model mới: `scripts/build_embeddings.py` rồi `scripts/build_index.py`).", "",
          "## Ví dụ", "",
          f"Viền xanh dương = query, xanh lá = đúng articleType, đỏ = sai ({n_good} ví dụ đúng, {n_bad} ví dụ sai).", "",
          "**Ví dụ đúng (cả 5 kết quả đúng):**", "", "![đúng](docs/eval_examples_correct.jpg)", "",
          "**Ví dụ sai (≤1/5 đúng):**", "", "![sai](docs/eval_examples_wrong.jpg)", "",
          "## Nhận xét", "", "<!--COMMENTS-->"]
    (ROOT / "EVALUATION.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    env = ROOT / ".env"
    lines = [l for l in (env.read_text().splitlines() if env.exists() else []) if not l.startswith("EMBEDDER=")]
    env.write_text("\n".join(lines + [f"EMBEDDER={best}"]) + "\n")
    print("best =", best)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", choices=list(config.MODELS))
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    if a.report:
        report()
    elif a.model:
        evaluate(a.model)
