"""Xoá nền sản phẩm bằng rembg (U2Net). Model lưu trong thư mục dự án (U2NET_HOME)."""
from __future__ import annotations

import threading

from PIL import Image

from . import config  # noqa: F401  (config đặt U2NET_HOME trước khi import rembg)

_session = None
_lock = threading.Lock()


def available() -> bool:
    try:
        import rembg  # noqa: F401
        return True
    except Exception:
        return False


def _get_session():
    global _session
    with _lock:
        if _session is None:
            from rembg import new_session
            _session = new_session("u2net", providers=["CPUExecutionProvider"])
        return _session


def remove_background(img: Image.Image, margin: float = 0.06, canvas: int = 0) -> Image.Image:
    """Trả ảnh RGB: sản phẩm đã tách, cắt theo bbox của mặt nạ (+lề), đặt lên nền trắng (giống ảnh trong kho).
    Nếu rembg không tìm thấy vật thể thì trả lại ảnh gốc."""
    from rembg import remove

    rgba = remove(img.convert("RGB"), session=_get_session()).convert("RGBA")
    alpha = rgba.split()[-1].point(lambda v: 255 if v > 32 else 0)
    bbox = alpha.getbbox()
    if bbox is None or (bbox[2] - bbox[0]) * (bbox[3] - bbox[1]) < 0.01 * img.width * img.height:
        return img.convert("RGB")
    x0, y0, x1, y1 = bbox
    mx, my = int((x1 - x0) * margin), int((y1 - y0) * margin)
    box = (max(0, x0 - mx), max(0, y0 - my), min(img.width, x1 + mx), min(img.height, y1 + my))
    rgba = rgba.crop(box)
    bg = Image.new("RGB", rgba.size, (255, 255, 255))
    bg.paste(rgba, mask=rgba.split()[-1])
    return bg

