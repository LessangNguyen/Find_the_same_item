import io

from PIL import Image

from conftest import png_bytes


def post(client, data: bytes, name="q.png", mime="image/png", **form):
    return client.post("/api/search", files={"file": (name, data, mime)}, data=form)


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    j = r.json()
    assert j["status"] == "ok" and j["products"] == 24 and j["categories"] == 3


def test_categories_with_counts(client):
    cats = {c["name"]: c["count"] for c in client.get("/api/categories").json()}
    assert cats == {"Topwear": 12, "Shoes": 6, "Bags": 6}


def test_search_auto(client):
    r = post(client, png_bytes((30, 200, 30)))
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["category_used"] == "Shoes" and j["auto"]["category"] == "Shoes"
    assert 0 < j["auto"]["vote_ratio"] <= 1
    assert j["count"] == 6 and j["score_type"] == "cosine" and j["took_ms"] >= 0
    assert all(p["category"] == "Shoes" for p in j["results"])
    assert {"id", "name", "colour", "score", "thumb_url"} <= set(j["results"][0])


def test_search_with_category_and_top_k(client):
    j = post(client, png_bytes((220, 30, 30)), category="Topwear", top_k="5").json()
    assert j["auto"] is None and j["category_used"] == "Topwear" and j["count"] == 5
    assert all(p["article_type"] == "Tshirts" for p in j["results"])


def test_search_forced_wrong_category_still_filters(client):
    j = post(client, png_bytes((220, 30, 30)), category="Bags").json()
    assert {p["category"] for p in j["results"]} == {"Bags"}


def test_search_top_k_validation(client):
    assert post(client, png_bytes(), top_k="51").status_code == 422
    assert post(client, png_bytes(), top_k="0").status_code == 422


def test_unknown_category(client):
    r = post(client, png_bytes(), category="Nope")
    assert r.status_code == 400 and "Danh mục" in r.json()["detail"]


def test_invalid_files(client):
    assert post(client, b"").status_code == 400
    assert post(client, b"hello world", "a.jpg", "image/jpeg").status_code == 400
    buf = io.BytesIO()
    Image.new("RGB", (20, 20)).save(buf, "GIF")
    assert post(client, buf.getvalue(), "a.gif", "image/gif").status_code == 415
    buf = io.BytesIO()
    Image.new("RGB", (20, 20)).save(buf, "BMP")
    assert post(client, buf.getvalue(), "a.bmp", "image/bmp").status_code == 415


def test_truncated_image(client):
    assert post(client, png_bytes(size=(200, 200))[:60]).status_code == 400


def test_too_large(client):
    r = post(client, b"\x89PNG" + b"0" * (10 * 1024 * 1024 + 10))
    assert r.status_code == 413


def test_webp_and_jpeg_accepted(client):
    assert post(client, png_bytes(fmt="WEBP"), "a.webp", "image/webp").status_code == 200
    assert post(client, png_bytes(fmt="JPEG"), "a.jpg", "image/jpeg").status_code == 200


def test_upload_not_stored(client, store):
    before = sorted(p.name for p in (store["root"] / "images").iterdir())
    post(client, png_bytes())
    assert before == sorted(p.name for p in (store["root"] / "images").iterdir())


def test_products_pagination_and_filter(client):
    j = client.get("/api/products", params={"page": 2, "page_size": 5}).json()
    assert j["total"] == 24 and len(j["items"]) == 5 and j["page"] == 2
    j = client.get("/api/products", params={"category": "Bags"}).json()
    assert j["total"] == 6 and {p["category"] for p in j["items"]} == {"Bags"}
    assert client.get("/api/products", params={"page": 0}).status_code == 422


def test_product_detail_and_404(client):
    assert client.get("/api/products/1").json()["id"] == 1
    assert client.get("/api/products/99999").status_code == 404


def test_similar(client):
    j = client.get("/api/products/1/similar", params={"top_k": 5}).json()
    assert j["count"] == 5 and all(p["id"] != 1 for p in j["results"])
    assert all(p["category"] == "Topwear" for p in j["results"])
    assert client.get("/api/products/99999/similar").status_code == 404


def test_media_served(client):
    assert client.get("/media/thumbs/1.jpg").status_code == 200
