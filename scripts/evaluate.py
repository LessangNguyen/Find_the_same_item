"""Giai đoạn 3: đánh giá.

- Chia 2 tập query KHÔNG trùng nhau (phân tầng theo danh mục, seed cố định):
  validation (500) dùng để chọn model và tham số; test (500) chỉ chạy MỘT lần để báo cáo.
- Tìm trên index 'all'. Loại khỏi kết quả: chính ảnh query và các bản gần trùng của nó (dHash Hamming <= 4);
  chúng cũng không được tính vào số ảnh liên quan (R) khi tính mAP.
- Đúng = cùng articleType.

Dùng:
  python scripts/evaluate.py val --model siglip2        # đo trên validation
  python scripts/evaluate.py bg                         # so sánh xoá nền (validation, model đã chọn trong .env)
  python scripts/evaluate.py test                       # chạy test MỘT LẦN (model + cấu hình đã chọn)
  python scripts/evaluate.py report                     # tổng hợp -> EVALUATION.md, chọn model, ghi .env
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
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from backend.app import config, db

SEED = 42
N_SPLIT = 500
DUP_HAMMING = 4
EVAL_DIR = config.ARTIFACTS_DIR / "eval"
ROOT = config.ROOT
K_FETCH = 80


# ------------------------------------------------------------------ dữ liệu
def load_meta():
    conn = db.connect(config.DB_PATH)
    rows = conn.execute("SELECT id, category, article_type, name, image_path, phash FROM products").fetchall()
    return {r["id"]: dict(r) for r in rows}


def make_splits(meta: dict, ids: np.ndarray) -> dict:
    """val/test không trùng nhau, mỗi tập phân tầng theo danh mục. Lưu để tái sử dụng."""
    f = EVAL_DIR / "splits.json"
    if f.exists():
        return json.loads(f.read_text())
    rng = random.Random(SEED)
    groups: dict[str, list[int]] = {}
    for pid in ids:
        groups.setdefault(meta[int(pid)]["category"], []).append(int(pid))
    total, want = len(ids), 2 * N_SPLIT
    chosen: list[tuple[str, int]] = []
    for c in sorted(groups):
        g = groups[c]
        q = min(len(g), max(2, round(want * len(g) / total)))
        chosen += [(c, p) for p in rng.sample(g, q)]
    rng.shuffle(chosen)
    chosen = chosen[:want]
    if len(chosen) < want:
        used = {p for _, p in chosen}
        rest = [int(p) for p in ids if int(p) not in used]
        chosen += [(meta[p]["category"], p) for p in rng.sample(rest, want - len(chosen))]
    chosen.sort(key=lambda t: (t[0], t[1]))
    val, test = [], []
    per_cat: dict[str, int] = {}
    for c, p in chosen:  # chia luân phiên trong từng danh mục -> hai tập cùng phân phối
        k = per_cat.get(c, 0)
        per_cat[c] = k + 1
        (val if k % 2 == 0 else test).append(p)
    # cân bằng đúng 500/500
    while len(val) > N_SPLIT:
        test.append(val.pop())
    while len(test) > N_SPLIT:
        val.append(test.pop())
    assert not set(val) & set(test)
    out = {"val": val, "test": test}
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(out))
    return out


def popcount_dist(gal: np.ndarray, q: int) -> np.ndarray:
    x = np.bitwise_xor(gal, np.uint64(q))
    return np.unpackbits(x.view(np.uint8).reshape(-1, 8), axis=1).sum(1)


class Gallery:
    def __init__(self, model: str):
        self.meta = load_meta()
        d = config.index_dir(model)
        self.index = faiss.read_index(str(d / "all.faiss"))
        self.ids = np.load(d / "all.ids.npy")
        z = np.load(config.emb_dir(model) / "all.npz")
        assert np.array_equal(z["ids"], self.ids)
        self.emb = z["emb"]
        self.pos = {int(p): i for i, p in enumerate(self.ids)}
        self.phash = np.array([int(self.meta[int(p)]["phash"], 16) for p in self.ids], dtype=np.uint64)
        self.types = np.array([self.meta[int(p)]["article_type"] for p in self.ids])
        self.type_count: dict[str, int] = {}
        for t in self.types:
            self.type_count[t] = self.type_count.get(t, 0) + 1
        self.splits = make_splits(self.meta, self.ids)

    def near_dups(self, qpid: int) -> np.ndarray:
        """Chỉ số (trong gallery) của chính query và các bản gần trùng."""
        d = popcount_dist(self.phash, int(self.phash[self.pos[qpid]]))
        m = d <= DUP_HAMMING
        m[self.pos[qpid]] = True
        return m

    def rank(self, qvecs: np.ndarray, qpids: list[int]):
        """Trả (danh sách articleType top-10 sau khi loại trùng, R cho từng query, số bản trùng bị loại)."""
        _, pos = self.index.search(np.ascontiguousarray(qvecs, dtype="float32"), K_FETCH)
        res, Rs, ndup = [], [], []
        for row, qp in zip(pos, qpids):
            dup = self.near_dups(qp)
            qt = self.meta[qp]["article_type"]
            keep = [p for p in row if p >= 0 and not dup[p]][:10]
            res.append([self.types[p] for p in keep])
            Rs.append(self.type_count[qt] - int(np.sum(dup & (self.types == qt))))
            ndup.append(int(dup.sum()) - 1)
        return res, Rs, ndup


def metrics(res: list[list[str]], q_types: list[str], Rs: list[int]) -> dict:
    p5, p10, ap = [], [], []
    for r, qt, R in zip(res, q_types, Rs):
        rel = [t == qt for t in r[:10]]
        p5.append(sum(rel[:5]) / 5)
        p10.append(sum(rel[:10]) / 10)
        hits, s = 0, 0.0
        for k, ok in enumerate(rel, 1):
            if ok:
                hits += 1
                s += hits / k
        ap.append(s / min(10, R) if R > 0 else 0.0)
    return {"P@5": float(np.mean(p5)), "P@10": float(np.mean(p10)), "mAP@10": float(np.mean(ap)), "n": len(res)}


def load_img(meta, pid) -> Image.Image:
    with Image.open(config.DATA_DIR / meta[int(pid)]["image_path"]) as im:
        return im.convert("RGB")


# ------------------------------------------------------------------ biến đổi
def transform(img: Image.Image, kind: str, rng: random.Random) -> Image.Image:
    w, h = img.size
    if kind == "crop":
        cw, ch = int(w * rng.uniform(0.6, 0.85)), int(h * rng.uniform(0.6, 0.85))
        x, y = rng.randint(0, w - cw), rng.randint(0, h - ch)
        return img.crop((x, y, x + cw, y + ch))
    if kind == "brightness":
        return ImageEnhance.Brightness(img).enhance(rng.choice([rng.uniform(0.5, 0.75), rng.uniform(1.3, 1.6)]))
    if kind == "rotate":
        return img.rotate(rng.uniform(-15, 15), resample=Image.BICUBIC, fillcolor=(255, 255, 255))
    return img


def foreground_mask(img: Image.Image) -> Image.Image | None:
    """Mặt nạ sản phẩm bằng ngưỡng khoảng cách tới màu nền ở viền (không dùng rembg để tránh vòng lặp).
    Trả None nếu ảnh không tách được (nền không đồng nhất / vật chiếm quá ít hoặc quá nhiều)."""
    from scipy import ndimage as ndi

    a = np.asarray(img.convert("RGB")).astype("int16")
    border = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])
    bg = np.median(border, axis=0)
    if border.std(axis=0).max() > 12:
        return None
    m = np.abs(a - bg).max(axis=2) > 28
    m = ndi.binary_closing(m, iterations=2)
    m = ndi.binary_fill_holes(m)
    m = ndi.binary_opening(m, iterations=1)
    frac = m.mean()
    if frac < 0.08 or frac > 0.75:
        return None
    return Image.fromarray((m * 255).astype("uint8"))


def random_background(size: int, rng: random.Random, pool: list[Image.Image]) -> Image.Image:
    kind = rng.choice(["solid", "gradient", "noise", "photo"])
    nrng = np.random.default_rng(rng.randrange(1 << 30))
    if kind == "solid":
        return Image.new("RGB", (size, size), tuple(rng.randint(0, 255) for _ in range(3)))
    if kind == "gradient":
        c1, c2 = nrng.integers(0, 255, 3), nrng.integers(0, 255, 3)
        tt = np.linspace(0, 1, size)[:, None, None]
        arr = np.repeat(c1[None, None, :] * (1 - tt) + c2[None, None, :] * tt, size, axis=1)
        if rng.random() < 0.5:
            arr = arr.transpose(1, 0, 2)
        return Image.fromarray(arr.astype("uint8"))
    if kind == "noise":
        base = nrng.integers(60, 200, 3)
        arr = np.clip(base + nrng.normal(0, 35, (size // 8, size // 8, 3)), 0, 255).astype("uint8")
        return Image.fromarray(arr).resize((size, size), Image.BICUBIC)
    # "photo": cắt một vùng từ ảnh sản phẩm khác, phóng to, làm mờ nhẹ (nền lộn xộn)
    src = rng.choice(pool)
    w, h = src.size
    cw = max(16, int(w * rng.uniform(0.25, 0.5)))
    ch = max(16, int(h * rng.uniform(0.25, 0.5)))
    x, y = rng.randint(0, w - cw), rng.randint(0, h - ch)
    return src.crop((x, y, x + cw, y + ch)).resize((size, size), Image.BICUBIC).filter(ImageFilter.GaussianBlur(2))


def composite(img: Image.Image, mask: Image.Image, rng: random.Random, pool: list[Image.Image], size: int = 384):
    """Ghép sản phẩm (theo mặt nạ) vào nền ngẫu nhiên, tỷ lệ và vị trí ngẫu nhiên."""
    bbox = mask.getbbox()
    fg, m = img.crop(bbox), mask.crop(bbox).filter(ImageFilter.GaussianBlur(0.8))
    scale = rng.uniform(0.5, 0.9) * size / max(fg.size)
    nw, nh = max(8, int(fg.width * scale)), max(8, int(fg.height * scale))
    fg, m = fg.resize((nw, nh), Image.LANCZOS), m.resize((nw, nh), Image.LANCZOS)
    bg = random_background(size, rng, pool)
    bg.paste(fg, (rng.randint(0, max(0, size - nw)), rng.randint(0, max(0, size - nh))), m)
    return bg


# ------------------------------------------------------------------ các chế độ
def eval_split(g: Gallery, embedder, split: str, robust: bool = True, timing: bool = False) -> dict:
    qpids = g.splits[split]
    qvecs = np.stack([g.emb[g.pos[p]] for p in qpids])
    qt = [g.meta[p]["article_type"] for p in qpids]
    res, Rs, nd = g.rank(qvecs, qpids)
    out = {"clean": metrics(res, qt, Rs), "avg_dups_removed": float(np.mean(nd)), "queries": len(qpids)}
    print(split, "clean", out["clean"], "dups/query", out["avg_dups_removed"])
    if robust:
        rng = random.Random(SEED)
        out["robust"] = {}
        for kind in ["crop", "brightness", "rotate"]:
            imgs = [transform(load_img(g.meta, p), kind, rng) for p in qpids]
            r2, R2, _ = g.rank(embedder.embed_images(imgs), qpids)
            out["robust"][kind] = metrics(r2, qt, R2)
            print(split, kind, out["robust"][kind])
    if timing:
        sample = [load_img(g.meta, p) for p in qpids[:110]]
        le, ls = [], []
        for i, im in enumerate(sample):
            t0 = time.perf_counter()
            v = embedder.embed_image(im)
            t1 = time.perf_counter()
            g.index.search(v.reshape(1, -1), K_FETCH)
            t2 = time.perf_counter()
            if i >= 10:
                le.append((t1 - t0) * 1000)
                ls.append((t2 - t1) * 1000)
        out["latency_ms"] = {"embed": float(np.mean(le)), "faiss_search": float(np.mean(ls)),
                             "total": float(np.mean(le) + np.mean(ls))}
    return out


def eval_bg(g: Gallery, embedder, split: str) -> dict:
    """So sánh trên query ghép nền ngẫu nhiên: (a) không xoá nền, (b) xoá nền bằng rembg. Kèm ảnh gốc làm mốc."""
    from backend.app import bgremove

    rng = random.Random(SEED + 1)
    pool = [load_img(g.meta, p) for p in random.Random(SEED).sample(list(map(int, g.ids)), 200)]
    pids, comps, origs = [], [], []
    for p in g.splits[split]:
        im = load_img(g.meta, p)
        mk = foreground_mask(im)
        if mk is None:
            continue
        pids.append(p)
        origs.append(im)
        comps.append(composite(im, mk, rng, pool))
    print(split, f"ghép nền được {len(pids)}/{len(g.splits[split])} query")
    qt = [g.meta[p]["article_type"] for p in pids]
    out = {"n_used": len(pids), "n_split": len(g.splits[split])}
    arms = {}
    r, R, _ = g.rank(embedder.embed_images(origs), pids)
    arms["original"] = metrics(r, qt, R)
    r, R, _ = g.rank(embedder.embed_images(comps), pids)
    arms["composited"] = metrics(r, qt, R)
    t0 = time.perf_counter()
    removed = [bgremove.remove_background(c) for c in comps]
    out["rembg_ms_per_image"] = (time.perf_counter() - t0) / len(comps) * 1000
    r, R, _ = g.rank(embedder.embed_images(removed), pids)
    arms["composited_rembg"] = metrics(r, qt, R)
    out["arms"] = arms
    for k, v in arms.items():
        print(split, k, v)
    out["better"] = arms["composited_rembg"]["mAP@10"] > arms["composited"]["mAP@10"]
    # lưu ảnh ví dụ
    docs = ROOT / "docs"
    docs.mkdir(exist_ok=True)
    S = 200
    sheet = Image.new("RGB", (S * 3, S * 5), "white")
    for r_i in range(5):
        for c_i, im in enumerate([origs[r_i], comps[r_i], removed[r_i]]):
            t = im.copy()
            t.thumbnail((S - 6, S - 6))
            sheet.paste(t, (c_i * S + 3, r_i * S + 3))
    sheet.save(docs / "bg_removal_examples.jpg", quality=90)
    return out


def run_val(model: str):
    from backend.app.embedder import Embedder
    g = Gallery(model)
    emb = Embedder(model)
    out = {"model": model, "hf_name": config.MODELS[model], "device": emb.device, "gallery": int(len(g.ids)),
           "dim": emb.dim, "n_article_types": len(g.type_count), **eval_split(g, emb, "val", True, True)}
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    (EVAL_DIR / f"val_{model}.json").write_text(json.dumps(out, indent=2))


def run_bg():
    from backend.app.embedder import Embedder
    model = config.EMBEDDER
    g = Gallery(model)
    out = eval_bg(g, Embedder(model), "val")
    out["model"] = model
    (EVAL_DIR / "bg_val.json").write_text(json.dumps(out, indent=2))
    env_set("REMOVE_BG_DEFAULT", "true" if out["better"] else "false")
    print("REMOVE_BG_DEFAULT =", out["better"])


def run_test(force: bool):
    lock = EVAL_DIR / "test_result.json"
    if lock.exists() and not force:
        raise SystemExit("Tập test đã chạy một lần (artifacts/eval/test_result.json). Không chạy lại để tránh overfit.")
    from backend.app.embedder import Embedder
    model = config.EMBEDDER
    g = Gallery(model)
    emb = Embedder(model)
    out = {"model": model, "hf_name": config.MODELS[model], "remove_bg_default": config.REMOVE_BG_DEFAULT,
           **eval_split(g, emb, "test", True, False)}
    out["bg"] = eval_bg(g, emb, "test")
    lock.write_text(json.dumps(out, indent=2))


def env_set(key: str, val: str):
    env = ROOT / ".env"
    lines = [l for l in (env.read_text().splitlines() if env.exists() else []) if not l.startswith(key + "=")]
    env.write_text("\n".join(lines + [f"{key}={val}"]) + "\n")


# ------------------------------------------------------------------ báo cáo
def _example_sheet(g: Gallery, want_correct: bool, path: Path, n_rows: int = 4) -> int:
    rng = random.Random(7)
    qpids = list(g.splits["val"])  # ví dụ lấy từ validation, không đụng tới test
    rng.shuffle(qpids)
    rows = []
    for qp in qpids:
        _, pos = g.index.search(g.emb[g.pos[qp]][None], K_FETCH)
        dup = g.near_dups(qp)
        top = [int(g.ids[p]) for p in pos[0] if p >= 0 and not dup[p]][:5]
        qt = g.meta[qp]["article_type"]
        ok = sum(g.meta[t]["article_type"] == qt for t in top)
        if (want_correct and ok == 5) or (not want_correct and ok <= 1):
            rows.append((qp, top))
        if len(rows) == n_rows:
            break
    S = 150
    sheet = Image.new("RGB", (S * 6 + 10, (S + 24) * len(rows)), "white")
    d = ImageDraw.Draw(sheet)
    for r, (qp, top) in enumerate(rows):
        y = r * (S + 24)
        qt = g.meta[qp]["article_type"]
        for c, pid in enumerate([qp] + top):
            im = load_img(g.meta, pid)
            im.thumbnail((S - 8, S - 8))
            x = c * S + (10 if c else 0)
            col = "blue" if c == 0 else ("green" if g.meta[pid]["article_type"] == qt else "red")
            d.rectangle([x, y, x + S - 4, y + S - 4], outline=col, width=4)
            sheet.paste(im, (x + 4, y + 4))
            d.text((x + 2, y + S), ("QUERY: " if c == 0 else "") + g.meta[pid]["article_type"][:22], fill="black")
    sheet.save(path, quality=90)
    return len(rows)


def f3(v):
    return f"{v:.3f}"


def report():
    res = {m: json.loads((EVAL_DIR / f"val_{m}.json").read_text()) for m in config.MODELS
           if (EVAL_DIR / f"val_{m}.json").exists()}
    best = max(res, key=lambda m: res[m]["clean"]["mAP@10"])
    env_set("EMBEDDER", best)
    r0 = res[best]
    ingest = json.loads((config.DATA_DIR / "ingest_report.json").read_text()) if (config.DATA_DIR / "ingest_report.json").exists() else None
    L = ["# EVALUATION", "",
         "## Thiết lập", "",
         f"- Kho ảnh: **{r0['gallery']}** sản phẩm đã làm sạch, {r0['n_article_types']} articleType.",
         "- Hai tập query **không trùng nhau**, phân tầng theo danh mục, seed 42: "
         "**validation 500** (chọn model, tham số, quyết định xoá nền) và **test 500** (chạy đúng một lần để báo cáo).",
         "- Tìm trên index `all` (FAISS IndexFlatIP, cosine). Loại khỏi kết quả **chính ảnh query và các bản gần trùng** "
         f"(dHash Hamming ≤ {DUP_HAMMING}; trung bình {r0['avg_dups_removed']:.2f} bản/query); các ảnh này cũng không được tính vào số ảnh liên quan khi tính mAP.",
         "- Đúng = cùng `articleType`. mAP@10 chuẩn hoá bằng min(10, số ảnh liên quan còn lại trong kho).",
         f"- Thiết bị: {r0['device']} (fp16 trên CUDA). Mọi số liệu là số đo thật từ `scripts/evaluate.py`."]
    if ingest:
        s = ingest["stats"]
        L += ["", "## Ghép dữ liệu", "",
              "Ảnh lấy từ `ceyda/fashion-products-small`; articleType, baseColour, productDisplayName lấy từ "
              "`ashraq/fashion-product-images-small`, ghép theo `id` (ép về int).", "",
              "| Bước | Số bản ghi |", "|---|---|"] + [f"| {k} | {v} |" for k, v in s.items()] + [f"| **Kho cuối cùng** | **{ingest['total']}** |"]
    L += ["", "## Validation: query sạch", "",
          "| Model | Dim | P@5 | P@10 | mAP@10 | Embed (ms/ảnh) | FAISS (ms) | Tổng (ms) |", "|---|---|---|---|---|---|---|---|"]
    for m, r in res.items():
        c, l = r["clean"], r["latency_ms"]
        L.append(f"| {r['hf_name']} | {r['dim']} | {f3(c['P@5'])} | {f3(c['P@10'])} | {f3(c['mAP@10'])} | {l['embed']:.1f} | {l['faiss_search']:.2f} | {l['total']:.1f} |")
    L += ["", "## Validation: độ bền (query bị biến đổi)", "",
          "Cắt ngẫu nhiên giữ 60–85% mỗi cạnh; đổi độ sáng (×0.5–0.75 hoặc ×1.3–1.6); xoay ±15°.", "",
          "| Model | Biến đổi | P@5 | P@10 | mAP@10 |", "|---|---|---|---|---|"]
    for m, r in res.items():
        L.append(f"| {r['hf_name']} | không (gốc) | {f3(r['clean']['P@5'])} | {f3(r['clean']['P@10'])} | {f3(r['clean']['mAP@10'])} |")
        for k, name in [("crop", "cắt ngẫu nhiên"), ("brightness", "đổi độ sáng"), ("rotate", "xoay nhẹ")]:
            v = r["robust"][k]
            L.append(f"| {r['hf_name']} | {name} | {f3(v['P@5'])} | {f3(v['P@10'])} | {f3(v['mAP@10'])} |")
    L += ["", f"## Model được chọn: `{best}` ({config.MODELS[best]})", "",
          "Chọn theo mAP@10 trên **validation**. Ghi vào `.env` (`EMBEDDER=...`); đổi model cần build lại embedding + index."]
    bgf = EVAL_DIR / "bg_val.json"
    if bgf.exists():
        b = json.loads(bgf.read_text())
        a = b["arms"]
        L += ["", "## Xoá nền (rembg/U2Net) – validation", "",
              f"Query là ảnh sản phẩm được **ghép vào nền ngẫu nhiên** (màu đơn sắc, gradient, nhiễu, cắt từ ảnh sản phẩm khác; tỷ lệ/vị trí ngẫu nhiên). "
              f"Mặt nạ lấy bằng ngưỡng màu nền nên chỉ dùng được {b['n_used']}/{b['n_split']} query (ảnh có nền đồng nhất). Model: `{b['model']}`.", "",
              "| Cách xử lý query | P@5 | P@10 | mAP@10 |", "|---|---|---|---|"]
        for k, name in [("original", "Ảnh gốc (mốc tham chiếu)"), ("composited", "Ghép nền, KHÔNG xoá nền"), ("composited_rembg", "Ghép nền + XOÁ NỀN")]:
            L.append(f"| {name} | {f3(a[k]['P@5'])} | {f3(a[k]['P@10'])} | {f3(a[k]['mAP@10'])} |")
        L += ["", f"Chi phí xoá nền: ~{b['rembg_ms_per_image']:.0f} ms/ảnh (CPU, onnxruntime).", "",
              f"**Quyết định:** xoá nền {'TỐT HƠN' if b['better'] else 'KHÔNG tốt hơn'} trên validation "
              f"→ `REMOVE_BG_DEFAULT={'true' if b['better'] else 'false'}` (luôn có thể bật/tắt bằng checkbox “Xoá nền” trên giao diện).", "",
              "![xoá nền: gốc | ghép nền | sau xoá nền](docs/bg_removal_examples.jpg)", "",
              "*Lưu ý: ảnh trong kho nền trắng, query ghép nền nhân tạo; số này không thay thế việc thử trên ảnh chụp thật "
              "(xem `scripts/eval_real_photos.py`).*"]
    tf = EVAL_DIR / "test_result.json"
    if tf.exists():
        t = json.loads(tf.read_text())
        L += ["", f"## Test (500 query, chạy một lần) – `{t['model']}`", "",
              "| Điều kiện | P@5 | P@10 | mAP@10 |", "|---|---|---|---|",
              f"| Query sạch | {f3(t['clean']['P@5'])} | {f3(t['clean']['P@10'])} | {f3(t['clean']['mAP@10'])} |"]
        for k, name in [("crop", "Cắt ngẫu nhiên"), ("brightness", "Đổi độ sáng"), ("rotate", "Xoay nhẹ")]:
            v = t["robust"][k]
            L.append(f"| {name} | {f3(v['P@5'])} | {f3(v['P@10'])} | {f3(v['mAP@10'])} |")
        ta = t["bg"]["arms"]
        for k, name in [("composited", "Ghép nền, không xoá nền"), ("composited_rembg", "Ghép nền + xoá nền")]:
            L.append(f"| {name} (n={t['bg']['n_used']}) | {f3(ta[k]['P@5'])} | {f3(ta[k]['P@10'])} | {f3(ta[k]['mAP@10'])} |")
    g = Gallery(best)
    n_good = _example_sheet(g, True, ROOT / "docs" / "eval_examples_correct.jpg")
    n_bad = _example_sheet(g, False, ROOT / "docs" / "eval_examples_wrong.jpg")
    L += ["", "## Ví dụ (lấy từ validation)", "",
          f"Viền xanh dương = query, xanh lá = đúng articleType, đỏ = sai ({n_good} ví dụ đúng, {n_bad} ví dụ sai).", "",
          "**Đúng (cả 5 kết quả đúng):**", "", "![đúng](docs/eval_examples_correct.jpg)", "",
          "**Sai (≤1/5 đúng):**", "", "![sai](docs/eval_examples_wrong.jpg)", "", "## Nhận xét", "", "<!--COMMENTS-->"]
    (ROOT / "EVALUATION.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("best =", best)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["val", "bg", "test", "report"])
    ap.add_argument("--model", choices=list(config.MODELS))
    ap.add_argument("--force-test", action="store_true", help="CHỈ dùng khi dữ liệu/model đổi hẳn; không dùng để tinh chỉnh")
    a = ap.parse_args()
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    if a.mode == "val":
        run_val(a.model)
    elif a.mode == "bg":
        run_bg()
    elif a.mode == "test":
        run_test(a.force_test)
    else:
        report()
