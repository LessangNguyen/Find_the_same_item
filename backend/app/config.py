"""Cấu hình trung tâm. Có thể ghi đè bằng biến môi trường hoặc file .env."""
from __future__ import annotations

import os
from pathlib import Path

# torch và faiss-cpu cùng nạp một runtime OpenMP trên Windows -> báo lỗi OMP #15. Cho phép chạy (xem DECISIONS.md).
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("U2NET_HOME", str(ROOT / "artifacts" / "u2net"))  # model rembg nằm trong dự án


def _load_dotenv() -> None:
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"'))


_load_dotenv()

MODELS = {
    "siglip2": "google/siglip2-base-patch16-224",
    "clip": "openai/clip-vit-base-patch32",
    "dinov2": "facebook/dinov2-base",
}

DATA_DIR = Path(os.getenv("DATA_DIR", ROOT / "data"))
ARTIFACTS_DIR = Path(os.getenv("ARTIFACTS_DIR", ROOT / "artifacts"))
DB_PATH = Path(os.getenv("DB_PATH", DATA_DIR / "products.db"))
IMAGES_DIR = DATA_DIR / "images"
THUMBS_DIR = DATA_DIR / "thumbs"
FRONTEND_DIST = Path(os.getenv("FRONTEND_DIST", ROOT / "frontend" / "dist"))

EMBEDDER = os.getenv("EMBEDDER", "siglip2")  # siglip2 | clip | dinov2
REMOVE_BG_DEFAULT = os.getenv("REMOVE_BG_DEFAULT", "false").lower() in ("1", "true", "yes")
SERPAPI_KEY = os.getenv("SERPAPI_KEY", "").strip()
USE_VLM = os.getenv("USE_VLM", "auto").lower()  # auto | true | false
MAX_UPLOAD_MB = 10
ALLOWED_TYPES = {"JPEG", "PNG", "WEBP"}
AUTO_NEIGHBORS = 20
MAX_TOP_K = 50
MIN_CATEGORY_SIZE = 50


def index_dir(model_key: str | None = None) -> Path:
    return ARTIFACTS_DIR / "index" / (model_key or EMBEDDER)


def emb_dir(model_key: str) -> Path:
    return ARTIFACTS_DIR / "emb" / model_key
