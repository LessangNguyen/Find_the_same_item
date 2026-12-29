"""Tìm kiếm trực tiếp trên Web qua SerpAPI (Google Images) rồi xếp hạng lại bằng Embedder (SigLIP2/CLIP).

Mọi ảnh tải về chỉ xử lý trong RAM, không lưu ra ổ đĩa.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import httpx
import numpy as np
from PIL import Image

from . import imageio, vlm
from .indexing import SearchIndex

COLORS = ["black", "white", "red", "blue", "green", "yellow", "pink", "purple", "orange", "brown", "grey", "beige", "silver", "gold"]
ITEMS = [
    "high top basketball sneakers", "high top canvas sneakers", "low top leather sneakers",
    "air cushioned running sneakers", "mesh running shoes",
    "leather dress shoes", "loafers", "sandals", "boots",
    "t-shirt", "polo shirt", "button shirt", "hoodie sweatshirt", "denim jacket", "leather jacket", "winter coat",
    "jeans", "trousers pants", "shorts", "dress", "skirt",
    "leather tote handbag", "crossbody bag", "backpack", "wallet",
    "stainless steel wristwatch", "leather strap wristwatch", "aviator sunglasses", "wayfarer sunglasses", "cap hat", "belt",
]
MAX_CANDIDATES = 60


def _top_colors(embedder, vec: np.ndarray) -> list[str]:
    c_vecs = embedder.embed_texts([f"{c} color" for c in COLORS])
    if c_vecs is None:
        return []
    scores = (c_vecs @ vec).tolist()
    ranked = sorted(zip(COLORS, scores), key=lambda t: -t[1])
    out = [ranked[0][0]]
    if len(ranked) > 1 and ranked[1][1] >= ranked[0][1] - 0.015:
        out.append(ranked[1][0])
    return out


def build_query(embedder, vec: np.ndarray, conn=None, index: SearchIndex | None = None, user_query: str = "",
                img: Image.Image | None = None) -> str:
    """Tạo câu query Google Images: giữ từ khoá người dùng; nếu trống ưu tiên VLM (nhận diện đúng mẫu), fallback về SigLIP2."""
    uq = user_query.strip()
    if uq:
        words = uq.lower().split()
        if len(words) <= 2:
            cols = [c for c in _top_colors(embedder, vec) if c not in words]
            if cols:
                return f"{uq} {' '.join(cols)}"
        return uq

    if img is not None:
        try:
            q = vlm.describe(img)
            if q:
                return q
        except Exception:
            pass

    cols = _top_colors(embedder, vec)
    i_vecs = embedder.embed_texts([f"a product photo of {it}" for it in ITEMS])
    if cols and i_vecs is not None:
        it = ITEMS[int(np.argmax(i_vecs @ vec))]
        # Tránh lặp màu nếu item đã có màu/chất liệu (vd silver + stainless steel)
        used = [c for c in cols if c not in it]
        return " ".join([*used, it])
    if index is not None and conn is not None:
        ids, _ = index.search(vec, "all", 1)
        if len(ids):
            r = conn.execute("SELECT colour, article_type FROM products WHERE id=?", (int(ids[0]),)).fetchone()
            if r:
                return " ".join(x for x in (r["colour"], r["article_type"]) if x)
    return "fashion product"


def _fetch_one(url: str) -> Image.Image | None:
    try:
        r = httpx.get(url, timeout=4.0, follow_redirects=True,
                      headers={"User-Agent": "Mozilla/5.0"})
        if r.status_code != 200 or len(r.content) > 5 * 1024 * 1024:
            return None
        return imageio.load_image(r.content)
    except Exception:
        return None


def search_web(embedder, query_vec: np.ndarray, query_text: str, api_key: str, top_k: int = 20) -> list[dict]:
    r = None
    for attempt in range(2):
        try:
            r = httpx.get(
                "https://serpapi.com/search.json",
                params={"engine": "google_images", "q": query_text, "api_key": api_key, "hl": "en", "gl": "us"},
                timeout=25.0,
            )
            break
        except httpx.TimeoutException:
            if attempt == 1:
                raise
    assert r is not None
    if r.status_code != 200:
        raise RuntimeError(f"SerpAPI trả lỗi HTTP {r.status_code}")
    data = r.json()
    if data.get("error"):
        raise RuntimeError(f"SerpAPI: {data['error']}")
    raw = [x for x in data.get("images_results", []) if x.get("thumbnail") or x.get("original")][:MAX_CANDIDATES]
    if not raw:
        return []

    urls = [x.get("thumbnail") or x.get("original") for x in raw]
    with ThreadPoolExecutor(max_workers=16) as ex:
        imgs = list(ex.map(_fetch_one, urls))

    valid = [(x, im) for x, im in zip(raw, imgs) if im is not None]
    if not valid:
        return []
    vecs = embedder.embed_images([im for _, im in valid])
    scores = (vecs @ query_vec).tolist()
    ranked = sorted(zip(valid, scores), key=lambda t: -t[1])[:top_k]
    return [
        {
            "title": x.get("title") or "Sản phẩm trên Web",
            "thumb_url": x.get("thumbnail") or x.get("original"),
            "image_url": x.get("original") or x.get("thumbnail"),
            "source_url": x.get("link") or x.get("original"),
            "source": x.get("source") or "",
            "score": round(float(s), 4),
        }
        for (x, _), s in ranked
    ]

