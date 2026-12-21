"""Xây và đọc FAISS index (một index/danh mục + index 'all')."""
from __future__ import annotations

import json
import re
from pathlib import Path

import faiss
import numpy as np

from . import config

faiss.omp_set_num_threads(1)  # tránh xung đột OpenMP với torch; IndexFlatIP một truy vấn vẫn đủ nhanh


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def build_indexes(emb: np.ndarray, ids: np.ndarray, categories: list[str], out: Path) -> dict:
    """emb: (N,D) đã L2-norm; ids/categories: song song với emb. Lưu vào `out`."""
    out.mkdir(parents=True, exist_ok=True)
    cats = np.array(categories)
    meta = {"dim": int(emb.shape[1]), "total": int(len(ids)), "categories": {}}

    def _save(name: str, vecs: np.ndarray, pids: np.ndarray) -> None:
        idx = faiss.IndexFlatIP(vecs.shape[1])
        idx.add(np.ascontiguousarray(vecs, dtype="float32"))
        faiss.write_index(idx, str(out / f"{name}.faiss"))
        np.save(out / f"{name}.ids.npy", pids.astype("int64"))  # vị trí vector -> product_id

    _save("all", emb, ids)
    for c in sorted(set(categories)):
        m = cats == c
        _save("cat_" + slug(c), emb[m], ids[m])
        meta["categories"][c] = int(m.sum())
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


class SearchIndex:
    def __init__(self, directory: Path | None = None):
        d = Path(directory or config.index_dir())
        if not (d / "meta.json").exists():
            raise FileNotFoundError(f"Chưa có index tại {d}. Chạy scripts/build_index.py")
        self.dir = d
        self.meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        self.categories: dict[str, int] = self.meta["categories"]
        self._idx: dict[str, tuple[faiss.Index, np.ndarray]] = {}
        for name in ["all"] + ["cat_" + slug(c) for c in self.categories]:
            self._idx[name] = (faiss.read_index(str(d / f"{name}.faiss")),
                               np.load(d / f"{name}.ids.npy"))

    def vector_of(self, product_id: int) -> np.ndarray | None:
        """Lấy lại vector đã lưu của một sản phẩm từ index 'all'."""
        if not hasattr(self, "_pos"):
            self._pos = {int(p): i for i, p in enumerate(self._idx["all"][1])}
        i = self._pos.get(int(product_id))
        return None if i is None else self._idx["all"][0].reconstruct(i)

    @property
    def dim(self) -> int:
        return self.meta["dim"]

    def search(self, vec: np.ndarray, category: str | None, k: int) -> tuple[np.ndarray, np.ndarray]:
        """Trả (product_ids, cosine_scores). category None/'all' -> index all."""
        name = "all" if category in (None, "all") else "cat_" + slug(category)
        if name not in self._idx:
            raise KeyError(category)
        index, pids = self._idx[name]
        k = min(k, index.ntotal)
        if k == 0:
            return np.array([], "int64"), np.array([], "float32")
        scores, pos = index.search(np.ascontiguousarray(vec.reshape(1, -1), dtype="float32"), k)
        keep = pos[0] >= 0
        return pids[pos[0][keep]], scores[0][keep]
