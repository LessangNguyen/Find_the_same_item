"""Đọc ảnh, xử lý EXIF, hash, thumbnail – dùng chung cho ingest và upload."""
from __future__ import annotations

import hashlib
import io

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

THUMB_SIZE = 320
MAX_SIDE = 1024  # ảnh lưu trong kho không cần lớn hơn


class ImageError(ValueError):
    pass


def load_image(data: bytes, allowed: set[str] | None = None) -> Image.Image:
    """Mở ảnh từ bytes, áp EXIF rotation, trả về RGB. Ném ImageError nếu hỏng."""
    try:
        img = Image.open(io.BytesIO(data))
        fmt = img.format
        img.load()
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError) as e:
        raise ImageError("Không đọc được ảnh (file hỏng hoặc không phải ảnh)") from e
    if allowed is not None and fmt not in allowed:
        raise ImageError(f"Định dạng {fmt} không được hỗ trợ")
    img = ImageOps.exif_transpose(img)
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        bg = Image.new("RGB", img.size, (255, 255, 255))
        bg.paste(img, mask=img.split()[-1])
        return bg
    return img.convert("RGB")


def pixel_hash(img: Image.Image) -> str:
    """Hash theo nội dung điểm ảnh (ảnh thu nhỏ 32x32) để bắt ảnh trùng dù mã hoá lại."""
    small = img.resize((32, 32), Image.BILINEAR)
    return hashlib.sha1(small.tobytes()).hexdigest()


def make_thumb(img: Image.Image) -> Image.Image:
    t = img.copy()
    t.thumbnail((THUMB_SIZE, THUMB_SIZE), Image.LANCZOS)
    return t


def limit_size(img: Image.Image) -> Image.Image:
    if max(img.size) > MAX_SIDE:
        img = img.copy()
        img.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
    return img


def dhash(img: Image.Image) -> str:
    """dHash 64 bit (hex 16 ký tự). Khoảng cách Hamming nhỏ (<=4) = ảnh gần như trùng."""
    g = img.convert("L").resize((9, 8), Image.LANCZOS)
    a = np.asarray(g, dtype="int16")
    bits = (a[:, :-1] > a[:, 1:]).ravel()
    s = "".join("1" if b else "0" for b in bits)
    return f"{int(s, 2):016x}"
