"""Embedder chung cho SigLIP2 / CLIP / DINOv2.

Mọi ảnh (kho + query) đi qua cùng một hàm `embed_images` -> cùng preprocessing.
Output luôn là vector float32 đã chuẩn hoá L2.
"""
from __future__ import annotations

import numpy as np
import torch
from PIL import Image

from . import config


def pick_device() -> str:
    if torch.cuda.is_available():
        return "cuda"
    if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


class Embedder:
    def __init__(self, key: str, device: str | None = None):
        from transformers import AutoImageProcessor, AutoModel

        if key not in config.MODELS:
            raise ValueError(f"Model không hợp lệ: {key}")
        self.key = key
        self.name = config.MODELS[key]
        self.device = device or pick_device()
        self.processor = AutoImageProcessor.from_pretrained(self.name)
        self.model = AutoModel.from_pretrained(self.name).eval().to(self.device)
        if self.device == "cuda":
            self.model = self.model.half()
        self.batch_size = 64 if self.device == "cuda" else 16
        self.dim = self._probe_dim()

    # --- lấy đúng vector ảnh theo từng kiểu output --------------------------------
    @torch.inference_mode()
    def _features(self, pixel_values: torch.Tensor) -> torch.Tensor:
        if self.key in ("siglip2", "clip"):
            # get_image_features trả Tensor (batch, dim) đã qua projection head
            out = self.model.get_image_features(pixel_values=pixel_values)
            if not isinstance(out, torch.Tensor):  # phòng bản transformers trả ModelOutput
                out = out.pooler_output
            return out
        # DINOv2: dùng CLS token của last_hidden_state (cùng là pooler_output sau layernorm)
        out = self.model(pixel_values=pixel_values)
        return out.pooler_output

    def _probe_dim(self) -> int:
        v = self.embed_images([Image.new("RGB", (64, 64), (128, 128, 128))])
        return int(v.shape[1])

    def _embed_batch(self, imgs: list[Image.Image]) -> np.ndarray:
        px = self.processor(images=imgs, return_tensors="pt")["pixel_values"].to(self.device)
        if self.device == "cuda":
            px = px.half()
        f = self._features(px).float()
        f = torch.nn.functional.normalize(f, dim=-1)
        return f.cpu().numpy().astype("float32")

    def embed_images(self, images: list[Image.Image]) -> np.ndarray:
        """Embed theo batch; tự giảm batch size khi hết bộ nhớ."""
        out: list[np.ndarray] = []
        i = 0
        while i < len(images):
            bs = min(self.batch_size, len(images) - i)
            try:
                out.append(self._embed_batch(images[i:i + bs]))
                i += bs
            except torch.cuda.OutOfMemoryError:
                torch.cuda.empty_cache()
                if self.batch_size == 1:
                    raise
                self.batch_size = max(1, self.batch_size // 2)
            except RuntimeError as e:
                if "out of memory" in str(e).lower() and self.batch_size > 1:
                    if self.device == "cuda":
                        torch.cuda.empty_cache()
                    self.batch_size = max(1, self.batch_size // 2)
                else:
                    raise
        return np.concatenate(out, axis=0) if out else np.zeros((0, 0), "float32")

    def embed_image(self, image: Image.Image) -> np.ndarray:
        return self.embed_images([image])[0]

    @torch.inference_mode()
    def embed_texts(self, texts: list[str]) -> np.ndarray | None:
        """Tính vector L2-norm cho danh sách text (chỉ siglip2/clip; dinov2 trả None)."""
        if self.key not in ("siglip2", "clip") or not texts:
            return None
        from transformers import AutoTokenizer

        if not hasattr(self, "_tokenizer"):
            self._tokenizer = AutoTokenizer.from_pretrained(self.name)
        kw = {"padding": "max_length", "max_length": 64, "truncation": True} if self.key == "siglip2" else {"padding": True, "truncation": True}
        inp = self._tokenizer(texts, return_tensors="pt", **kw).to(self.device)
        out = self.model.get_text_features(**inp)
        if not isinstance(out, torch.Tensor):
            out = out.pooler_output
        f = torch.nn.functional.normalize(out.float(), dim=-1)
        return f.cpu().numpy().astype("float32")
