"""Nhận diện tên sản phẩm / thương hiệu / dòng sản phẩm từ ảnh bằng Qwen2.5-VL-3B trên GPU (tuỳ chọn)."""
from __future__ import annotations

import re
import threading

import torch
from PIL import Image

from . import config

MODEL_ID = "Qwen/Qwen2.5-VL-3B-Instruct"
PROMPT = (
    "Identify the main product in this image for a Google Images search. "
    "Reply ONLY with 3 to 7 English words: brand, exact model name if recognizable, item type, and main colors. "
    "Do NOT mention shoe size, price, or punctuation."
)

_proc = None
_model = None
_lock = threading.Lock()


def supported() -> bool:
    if config.USE_VLM == "false":
        return False
    if not torch.cuda.is_available():
        return config.USE_VLM == "true"
    vram_gb = torch.cuda.get_device_properties(0).total_memory / 1e9
    return vram_gb >= 10.0 or config.USE_VLM == "true"


def load() -> bool:
    global _proc, _model
    if not supported():
        return False
    with _lock:
        if _model is not None:
            return True
        from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration

        _proc = AutoProcessor.from_pretrained(MODEL_ID, min_pixels=128 * 28 * 28, max_pixels=384 * 28 * 28)
        _model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
            MODEL_ID, torch_dtype=torch.float16, device_map="cuda" if torch.cuda.is_available() else "cpu"
        ).eval()
        return True


def describe(img: Image.Image) -> str | None:
    """Trả về chuỗi query ngắn gọn (3-7 từ) hoặc None nếu không bật/lỗi."""
    if not load():
        return None
    im = img.convert("RGB")
    msgs = [{"role": "user", "content": [{"type": "image", "image": im}, {"type": "text", "text": PROMPT}]}]
    txt = _proc.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    inp = _proc(text=[txt], images=[im], padding=True, return_tensors="pt").to(dev)
    with torch.inference_mode():
        out = _model.generate(**inp, max_new_tokens=24, do_sample=False)
    ans = _proc.batch_decode(out[:, inp["input_ids"].shape[1]:], skip_special_tokens=True)[0]
    ans = re.sub(r"\bsize\s+\d+(?:\.\d+)?\b", "", ans, flags=re.I)
    ans = re.sub(r"[,.\"'`]+", " ", ans)
    return " ".join(ans.split()) or None

