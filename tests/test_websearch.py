from backend.app import config, websearch
from conftest import png_bytes


def post_web(client, data, **form):
    return client.post("/api/search_web", files={"file": ("q.png", data, "image/png")}, data=form)


def test_search_web_requires_key(client, monkeypatch):
    monkeypatch.setattr(config, "SERPAPI_KEY", "")
    r = post_web(client, png_bytes())
    assert r.status_code == 503 and "SERPAPI_KEY" in r.json()["detail"]


def test_search_web_reranks_by_cosine(client, monkeypatch):
    monkeypatch.setattr(config, "SERPAPI_KEY", "dummy")
    monkeypatch.setattr(config, "REMOVE_BG_DEFAULT", False)

    class FakeResp:
        status_code = 200

        def json(self):
            return {
                "images_results": [
                    {"title": "Blue Bag", "thumbnail": "https://ex/blue.png", "original": "https://ex/blue_full.png", "link": "https://shop/1", "source": "ShopA"},
                    {"title": "Red Shoe", "thumbnail": "https://ex/red.png", "original": "https://ex/red_full.png", "link": "https://shop/2", "source": "ShopB"},
                ]
            }

    monkeypatch.setattr(websearch.httpx, "get", lambda *a, **kw: FakeResp())

    def fake_fetch(url):
        from PIL import Image
        import io
        # query là màu đỏ (220,30,30) -> ảnh đỏ phải xếp trên ảnh xanh
        b = png_bytes((220, 30, 30)) if "red" in url else png_bytes((20, 30, 230))
        return Image.open(io.BytesIO(b)).convert("RGB")

    monkeypatch.setattr(websearch, "_fetch_one", fake_fetch)

    r = post_web(client, png_bytes((220, 30, 30)), query="red shoes", top_k="2")
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["query_used"] == "red shoes" and j["count"] == 2
    assert j["results"][0]["title"] == "Red Shoe"
    assert j["results"][0]["score"] >= j["results"][1]["score"]
    assert j["results"][0]["source_url"] == "https://shop/2"

