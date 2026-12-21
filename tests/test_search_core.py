import io

import numpy as np
import pytest
from PIL import Image

from backend.app import imageio, search as svc
from backend.app.indexing import slug
from conftest import ColourEmbedder, make_img


# ---------- preprocessing ----------
def test_load_image_exif_rotation():
    img = Image.new("RGB", (40, 20), (255, 0, 0))
    exif = Image.Exif()
    exif[0x0112] = 6  # xoay 90° theo chiều kim đồng hồ khi hiển thị
    buf = io.BytesIO()
    img.save(buf, "JPEG", exif=exif)
    out = imageio.load_image(buf.getvalue(), {"JPEG"})
    assert out.size == (20, 40)


def test_load_image_rgba_to_rgb_white_background():
    buf = io.BytesIO()
    Image.new("RGBA", (10, 10), (0, 0, 0, 0)).save(buf, "PNG")
    out = imageio.load_image(buf.getvalue(), {"PNG"})
    assert out.mode == "RGB" and out.getpixel((0, 0)) == (255, 255, 255)


def test_load_image_rejects_garbage_and_format():
    with pytest.raises(imageio.ImageError):
        imageio.load_image(b"not an image")
    buf = io.BytesIO()
    Image.new("RGB", (10, 10)).save(buf, "BMP")
    with pytest.raises(imageio.ImageError, match="không được hỗ trợ"):
        imageio.load_image(buf.getvalue(), {"JPEG", "PNG", "WEBP"})


def test_pixel_hash_detects_reencoded_duplicates():
    a = make_img((10, 200, 10), 1, (128, 128))
    buf = io.BytesIO()
    a.save(buf, "PNG")
    b = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
    assert imageio.pixel_hash(a) == imageio.pixel_hash(b)
    assert imageio.pixel_hash(a) != imageio.pixel_hash(make_img((200, 10, 10), 1, (128, 128)))


def test_embedding_is_l2_normalised_and_deterministic():
    e = ColourEmbedder()
    v1, v2 = e.embed_image(make_img((1, 2, 3))), e.embed_image(make_img((1, 2, 3)))
    assert np.allclose(np.linalg.norm(v1), 1, atol=1e-5) and np.array_equal(v1, v2)


def test_slug():
    assert slug("Flip Flops") == "flip_flops"


# ---------- search / lọc danh mục ----------
def test_search_returns_most_similar_in_category(store):
    vec = store["emb"].embed_image(make_img((220, 30, 30), 500))
    res = svc.search(store["conn"], store["index"], vec, "Topwear", 5)
    assert len(res) == 5
    assert all(r["category"] == "Topwear" for r in res)
    assert [r["article_type"] for r in res[:6]].count("Tshirts") >= 5
    assert res[0]["score"] >= res[-1]["score"]


def test_category_filter_excludes_others(store):
    vec = store["emb"].embed_image(make_img((220, 30, 30), 500))
    res = svc.search(store["conn"], store["index"], vec, "Shoes", 10)
    assert {r["category"] for r in res} == {"Shoes"}


def test_exclude_id(store):
    vec = store["index"].vector_of(1)
    res = svc.search(store["conn"], store["index"], vec, "all", 5, exclude_id=1)
    assert all(r["id"] != 1 for r in res)


def test_auto_category_vote(store):
    vec = store["emb"].embed_image(make_img((30, 200, 30), 501))
    auto = svc.predict_category(store["conn"], store["index"], vec)
    assert auto["category"] == "Shoes"
    assert 0 < auto["vote_ratio"] <= 1
    assert abs(sum(v["ratio"] for v in auto["votes"]) - 1) < 0.02 or len(auto["votes"]) == 5
