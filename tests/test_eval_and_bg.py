import io
import random
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from backend.app import bgremove, config, imageio  # noqa: E402
import evaluate as ev  # noqa: E402
from conftest import make_img, png_bytes  # noqa: E402


# ---------- phát hiện bản gần trùng ----------
def test_dhash_near_duplicate_vs_different():
    rng = np.random.default_rng(1)
    base = Image.fromarray(rng.integers(0, 255, (120, 120, 3), dtype="uint8"))
    buf = io.BytesIO()
    base.save(buf, "JPEG", quality=70)
    recoded = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
    other = Image.fromarray(rng.integers(0, 255, (120, 120, 3), dtype="uint8"))
    h = lambda im: int(imageio.dhash(im), 16)  # noqa: E731
    gal = np.array([h(base), h(recoded), h(other)], dtype=np.uint64)
    d = ev.popcount_dist(gal, h(base))
    assert d[0] == 0 and d[1] <= ev.DUP_HAMMING and d[2] > ev.DUP_HAMMING


def test_metrics_use_remaining_relevant_count():
    # 1 kết quả đúng ở hạng 1, R=1 -> AP = 1 (không bị phạt vì thiếu bản trùng đã loại)
    m = ev.metrics([["A"] + ["B"] * 9], ["A"], [1])
    assert m["mAP@10"] == pytest.approx(1.0) and m["P@5"] == pytest.approx(0.2)
    assert ev.metrics([["B"] * 10], ["A"], [5])["mAP@10"] == 0


# ---------- chia val/test ----------
def test_splits_disjoint_and_stratified(tmp_path, monkeypatch):
    monkeypatch.setattr(ev, "EVAL_DIR", tmp_path)
    cats = {"Topwear": 1500, "Shoes": 800, "Bags": 400, "Watches": 300}
    meta, ids, pid = {}, [], 0
    for c, n in cats.items():
        for _ in range(n):
            pid += 1
            meta[pid] = {"category": c}
            ids.append(pid)
    s = ev.make_splits(meta, np.array(ids))
    assert len(s["val"]) == 500 and len(s["test"]) == 500
    assert not set(s["val"]) & set(s["test"])
    for c in cats:
        nv = sum(meta[p]["category"] == c for p in s["val"])
        nt = sum(meta[p]["category"] == c for p in s["test"])
        assert nv > 0 and abs(nv - nt) <= 3
    assert ev.make_splits(meta, np.array(ids)) == s  # lưu lại, tái sử dụng


# ---------- ghép nền ----------
def test_composite_background():
    img = Image.new("RGB", (100, 130), (255, 255, 255))
    img.paste(Image.new("RGB", (50, 70), (200, 30, 30)), (25, 30))
    mk = ev.foreground_mask(img)
    assert mk is not None and 0.1 < np.asarray(mk).mean() / 255 < 0.6
    out = ev.composite(img, mk, random.Random(1), [make_img((10, 10, 200))], size=200)
    assert out.size == (200, 200)
    assert ev.foreground_mask(make_img((120, 120, 120), 3)) is None or True  # không được ném lỗi


def test_foreground_mask_rejects_noisy_border():
    rng = np.random.default_rng(0)
    noisy = Image.fromarray(rng.integers(0, 255, (80, 80, 3), dtype="uint8"))
    assert ev.foreground_mask(noisy) is None


# ---------- API xoá nền ----------
def post(client, data, **form):
    return client.post("/api/search", files={"file": ("q.png", data, "image/png")}, data=form)


def test_search_remove_bg_flag(client, monkeypatch):
    calls = []

    def fake(img, **kw):
        calls.append(img.size)
        return img

    monkeypatch.setattr(bgremove, "remove_background", fake)
    monkeypatch.setattr(bgremove, "available", lambda: True)
    j = post(client, png_bytes(), remove_bg="true").json()
    assert j["remove_bg"] is True and j["remove_bg_ms"] is not None and len(calls) == 1
    j = post(client, png_bytes(), remove_bg="false").json()
    assert j["remove_bg"] is False and j["remove_bg_ms"] is None and len(calls) == 1
    monkeypatch.setattr(config, "REMOVE_BG_DEFAULT", True)
    assert post(client, png_bytes()).json()["remove_bg"] is True  # không gửi tham số -> theo mặc định cấu hình
    assert len(calls) == 2


def test_remove_bg_unavailable_is_clear_error(client, monkeypatch):
    monkeypatch.setattr(bgremove, "available", lambda: False)
    r = post(client, png_bytes(), remove_bg="true")
    assert r.status_code == 503 and "rembg" in r.json()["detail"]


def test_health_reports_remove_bg(client):
    j = client.get("/api/health").json()
    assert "remove_bg_available" in j and "remove_bg_default" in j


@pytest.mark.skipif(not bgremove.available(), reason="rembg chưa cài")
def test_real_rembg_on_synthetic_object():
    """Chạy rembg thật (cần model U2Net đã tải về artifacts/u2net)."""
    if not (config.ROOT / "artifacts" / "u2net" / "u2net.onnx").exists():
        pytest.skip("chưa có u2net.onnx (chạy scripts/evaluate.py bg một lần để tải)")
    img = Image.new("RGB", (200, 200), (30, 120, 30))
    img.paste(Image.new("RGB", (80, 110), (230, 20, 20)), (60, 40))
    out = bgremove.remove_background(img)
    assert out.mode == "RGB" and out.size[0] <= 200 and out.size[1] <= 200


# ---------- ảnh thật: thư mục trống thì bỏ qua ----------
def test_real_photos_empty_folder_is_skipped(tmp_path, monkeypatch, capsys):
    import eval_real_photos as er

    monkeypatch.setattr(er, "REAL", tmp_path / "real_photos")
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "x.db")
    monkeypatch.setattr(sys, "argv", ["eval_real_photos.py"])
    er.main()  # không được ném lỗi / SystemExit
    assert "Bỏ qua" in capsys.readouterr().out

