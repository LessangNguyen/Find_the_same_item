"""Fixture: kho sản phẩm nhỏ tổng hợp (ảnh màu đơn sắc) + embedder đơn giản, KHÔNG cần model thật."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import io

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend.app import config, db
from backend.app.indexing import SearchIndex, build_indexes
from backend.app.main import create_app

# (danh mục, articleType, màu RGB)
SPEC = [
    ("Topwear", "Tshirts", (220, 30, 30)),
    ("Topwear", "Shirts", (30, 30, 220)),
    ("Shoes", "Casual Shoes", (30, 200, 30)),
    ("Bags", "Handbags", (200, 200, 30)),
]
PER = 6


class ColourEmbedder:
    """Embedder giả đơn giản: vector = màu trung bình theo lưới 4x4, L2-norm."""
    name = "test/colour-embedder"
    device = "cpu"
    dim = 48

    def embed_image(self, img: Image.Image) -> np.ndarray:
        a = np.asarray(img.convert("RGB").resize((4, 4), Image.BILINEAR), dtype="float32").ravel()
        a = a - 100.0
        return (a / (np.linalg.norm(a) + 1e-9)).astype("float32")

    def embed_images(self, imgs):
        return np.stack([self.embed_image(i) for i in imgs])

    def embed_texts(self, texts):
        return None


def make_img(colour, seed=0, size=(96, 96)):
    rng = np.random.default_rng(seed)
    arr = np.clip(np.array(colour, dtype="int16") + rng.integers(-12, 12, (*size, 3)), 0, 255).astype("uint8")
    return Image.fromarray(arr, "RGB")


@pytest.fixture(scope="session")
def store(tmp_path_factory):
    root = tmp_path_factory.mktemp("store")
    (root / "images").mkdir()
    (root / "thumbs").mkdir()
    conn = db.connect(root / "p.db")
    emb = ColourEmbedder()
    ids, vecs, cats = [], [], []
    pid = 1
    for cat, atype, colour in SPEC:
        for k in range(PER):
            img = make_img(colour, seed=pid)
            img.save(root / "images" / f"{pid}.jpg")
            img.save(root / "thumbs" / f"{pid}.jpg")
            conn.execute(
                "INSERT INTO products (id,name,gender,master_category,sub_category,category,article_type,colour,"
                "season,year,usage,image_path,thumb_path,hash,source) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (pid, f"{atype} {pid}", "Men" if pid % 2 else "Women", "Apparel", cat, cat, atype, str(colour),
                 "Summer", 2012, "Casual", f"images/{pid}.jpg", f"thumbs/{pid}.jpg", f"h{pid}", "test"))
            ids.append(pid)
            vecs.append(emb.embed_image(img))
            cats.append(cat)
            pid += 1
    conn.commit()
    build_indexes(np.stack(vecs), np.array(ids), cats, root / "index")
    return {"root": root, "conn": conn, "index": SearchIndex(root / "index"), "emb": emb}


@pytest.fixture()
def client(store, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", store["root"])
    app = create_app(embedder=store["emb"], index=store["index"], conn=store["conn"])
    with TestClient(app) as c:
        yield c


def png_bytes(colour=(220, 30, 30), size=(96, 96), fmt="PNG"):
    buf = io.BytesIO()
    make_img(colour, 999, size).save(buf, fmt)
    return buf.getvalue()
