"""Tìm kiếm trực tiếp trên Web qua SerpAPI (Google Images) rồi xếp hạng lại bằng Embedder (SigLIP2/CLIP).

Mọi ảnh tải về chỉ xử lý trong RAM, không lưu ra ổ đĩa.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import httpx
import numpy as np
from PIL import Image

from . import imageio
from .indexing import SearchIndex

COLORS = ["black", "white", "red", "blue", "green", "yellow", "pink", "purple", "orange", "brown", "grey", "beige"]
ITEMS = [
    "sneakers running shoes", "sport shoes", "leather dress shoes", "sandals", "boots",
    "t-shirt", "polo shirt", "button shirt", "hoodie sweatshirt", "jacket coat",
    "jeans", "trousers pants", "shorts", "dress", "skirt",
    "handbag purse", "backpack", "wallet", "watch", "sunglasses", "cap hat", "belt",
]
MAX_CANDIDATES = 32


def guess_query(embedder, vec: np.ndarray, conn, index: SearchIndex) -> str:
    """Đoán từ khoá tiếng Anh ngắn gọn từ ảnh để tìm trên Google Images."""
    c_vecs = embedder.embed_texts([f"{c} color" for c in COLORS])
    i_vecs = embedder.embed_texts([f"a product photo of {it}" for it in ITEMS])
    if c_vecs is not None and i_vecs is not None:
        c = COLORS[int(np.argmax(c_vecs @ vec))]
        it = ITEMS[int(np.argmax(i_vecs @ vec))]
        return f"{c} {it}"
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
    r = httpx.get(
        "https://serpapi.com/search.json",
        params={"engine": "google_images", "q": query_text, "api_key": api_key, "hl": "en", "gl": "us"},
        timeout=15.0,
    )
    if r.status_code != 200:
        raise RuntimeError(f"SerpAPI trả lỗi HTTP {r.status_code}")
    data = r.json()
    if data.get("error"):
        raise RuntimeError(f"SerpAPI: {data['error']}")
    raw = [x for x in data.get("images_results", []) if x.get("thumbnail") or x.get("original")][:MAX_CANDIDATES]
    if not raw:
        return []

    urls = [x.get("thumbnail") or x.get("original") for x in raw]
    with ThreadPoolExecutor(max_workers=12) as ex:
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
