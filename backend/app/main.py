"""FastAPI app: API tìm kiếm ảnh + phục vụ frontend build."""
from __future__ import annotations

import time
from contextlib import asynccontextmanager

import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import bgremove, config, db, imageio, search as svc, vlm, websearch
from .indexing import SearchIndex

MAX_BYTES = config.MAX_UPLOAD_MB * 1024 * 1024


def create_app(embedder=None, index: SearchIndex | None = None, conn=None) -> FastAPI:
    """Có thể tiêm embedder/index/conn (dùng cho test); mặc định load một lần lúc khởi động."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.conn = conn or (db.connect(config.DB_PATH) if config.DB_PATH.exists() else None)
        if index is not None:
            app.state.index = index
        elif (config.index_dir() / "meta.json").exists():
            app.state.index = SearchIndex()
        else:
            app.state.index = None
        if embedder is not None:
            app.state.embedder = embedder
        else:
            from .embedder import Embedder
            app.state.embedder = Embedder(config.EMBEDDER)
            if config.SERPAPI_KEY:
                vlm.load()  # nạp sẵn Qwen2.5-VL nếu có GPU >= 10GB VRAM
        yield

    app = FastAPI(title="Tìm sản phẩm bằng hình ảnh", lifespan=lifespan)

    def S(name):  # truy cập state
        return getattr(app.state, name)

    @app.get("/api/health")
    def health():
        idx = S("index")
        return {"status": "ok", "model": S("embedder").name, "device": S("embedder").device,
                "products": idx.meta["total"] if idx else 0,
                "categories": len(idx.categories) if idx else 0,
                "remove_bg_available": bgremove.available(), "remove_bg_default": config.REMOVE_BG_DEFAULT,
                "web_search_available": bool(config.SERPAPI_KEY)}

    @app.get("/api/categories")
    def categories():
        return [{"name": k, "count": v} for k, v in
                sorted(S("index").categories.items(), key=lambda kv: -kv[1])]

    @app.get("/api/filters")
    def filters():
        c = S("conn")
        return {
            "colours": [r[0] for r in c.execute(
                "SELECT colour FROM products WHERE colour IS NOT NULL GROUP BY colour ORDER BY COUNT(*) DESC")],
            "genders": [r[0] for r in c.execute(
                "SELECT gender FROM products WHERE gender IS NOT NULL GROUP BY gender ORDER BY COUNT(*) DESC")],
        }

    @app.get("/api/samples")
    def samples(n: int = Query(6, ge=1, le=12)):
        """Ảnh mẫu: lấy xác định (id nhỏ nhất) của vài danh mục lớn nhất."""
        out = []
        for cat in [c["name"] for c in categories() if c["name"] != "Others"][:n]:
            r = S("conn").execute("SELECT * FROM products WHERE category=? ORDER BY id LIMIT 1", (cat,)).fetchone()
            if r:
                out.append(db.row_to_dict(r))
        return out

    async def _read_upload(file: UploadFile):
        data = await file.read(MAX_BYTES + 1)
        if not data:
            raise HTTPException(400, "File rỗng.")
        if len(data) > MAX_BYTES:
            raise HTTPException(413, f"Ảnh vượt quá {config.MAX_UPLOAD_MB} MB.")
        try:
            return imageio.load_image(data, config.ALLOWED_TYPES)
        except imageio.ImageError as e:
            code = 415 if "không được hỗ trợ" in str(e) else 400
            raise HTTPException(code, f"{e}. Chỉ nhận JPG, PNG, WEBP hợp lệ.")

    def _maybe_remove_bg(img, remove_bg: bool | None):
        use_bg = config.REMOVE_BG_DEFAULT if remove_bg is None else remove_bg
        if not use_bg:
            return img, False, None
        if not bgremove.available():
            raise HTTPException(503, "Chưa cài rembg nên không xoá nền được.")
        tb = time.perf_counter()
        try:
            out = bgremove.remove_background(img)
        except Exception as e:  # noqa: BLE001
            raise HTTPException(500, f"Xoá nền thất bại: {type(e).__name__}")
        return out, True, round((time.perf_counter() - tb) * 1000, 1)

    @app.post("/api/search")
    async def search_api(file: UploadFile = File(...), category: str = Form("auto"),
                         top_k: int = Form(20, ge=1, le=config.MAX_TOP_K),
                         remove_bg: bool | None = Form(None)):
        t0 = time.perf_counter()
        img = await _read_upload(file)
        cats = S("index").categories
        if category not in ("auto", "all") and category not in cats:
            raise HTTPException(400, f"Danh mục không tồn tại: {category}")
        img, use_bg, bg_ms = _maybe_remove_bg(img, remove_bg)
        vec = S("embedder").embed_image(img)
        auto = None
        used = category
        if category == "auto":
            auto = svc.predict_category(S("conn"), S("index"), vec)
            used = auto["category"]
        results = svc.search(S("conn"), S("index"), vec, used, top_k)
        return {
            "requested_category": category,
            "category_used": used,
            "auto": auto,
            "count": len(results),
            "results": results,
            "model": S("embedder").name,
            "took_ms": round((time.perf_counter() - t0) * 1000, 1),
            "score_type": "cosine",
            "remove_bg": use_bg,
            "remove_bg_ms": bg_ms,
        }

    @app.post("/api/search_web")
    async def search_web_api(file: UploadFile = File(...), query: str = Form(""),
                             top_k: int = Form(20, ge=1, le=32),
                             remove_bg: bool | None = Form(None)):
        t0 = time.perf_counter()
        if not config.SERPAPI_KEY:
            raise HTTPException(503, "Chưa cấu hình SERPAPI_KEY trong .env.")
        img = await _read_upload(file)
        img, use_bg, bg_ms = _maybe_remove_bg(img, remove_bg)
        emb = S("embedder")
        vec = emb.embed_image(img)
        q = websearch.build_query(emb, vec, S("conn"), S("index"), query, img=img)
        try:
            results = websearch.search_web(emb, vec, q, config.SERPAPI_KEY, top_k)
        except Exception as e:  # noqa: BLE001
            raise HTTPException(502, f"Tìm kiếm trên Web thất bại: {e}")
        return {
            "query_used": q,
            "count": len(results),
            "results": results,
            "model": emb.name,
            "took_ms": round((time.perf_counter() - t0) * 1000, 1),
            "score_type": "cosine",
            "remove_bg": use_bg,
            "remove_bg_ms": bg_ms,
        }

    @app.get("/api/products")
    def products(page: int = Query(1, ge=1), page_size: int = Query(24, ge=1, le=100),
                 category: str | None = None, gender: str | None = None, colour: str | None = None):
        where, args = [], []
        for col, val in (("category", category), ("gender", gender), ("colour", colour)):
            if val:
                where.append(f"{col}=?")
                args.append(val)
        w = (" WHERE " + " AND ".join(where)) if where else ""
        c = S("conn")
        total = c.execute(f"SELECT COUNT(*) FROM products{w}", args).fetchone()[0]
        rows = c.execute(f"SELECT * FROM products{w} ORDER BY id LIMIT ? OFFSET ?",
                         args + [page_size, (page - 1) * page_size]).fetchall()
        return {"page": page, "page_size": page_size, "total": total,
                "items": [db.row_to_dict(r) for r in rows]}

    def _get(pid: int) -> dict:
        r = S("conn").execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        if not r:
            raise HTTPException(404, "Không tìm thấy sản phẩm.")
        return db.row_to_dict(r)

    @app.get("/api/products/{pid}")
    def product(pid: int):
        return _get(pid)

    @app.get("/api/products/{pid}/similar")
    def similar(pid: int, top_k: int = Query(12, ge=1, le=config.MAX_TOP_K), same_category: bool = True):
        p = _get(pid)
        vec = S("index").vector_of(pid)
        if vec is None:
            raise HTTPException(404, "Sản phẩm chưa có trong index.")
        res = svc.search(S("conn"), S("index"), vec, p["category"] if same_category else "all",
                         top_k, exclude_id=pid)
        return {"product": p, "count": len(res), "results": res, "score_type": "cosine"}

    # --- media + frontend ---------------------------------------------------------
    for sub in ("images", "thumbs"):
        d = config.DATA_DIR / sub
        d.mkdir(parents=True, exist_ok=True)
        app.mount(f"/media/{sub}", StaticFiles(directory=d), name=sub)

    dist = config.FRONTEND_DIST
    if (dist / "index.html").exists():
        if (dist / "assets").exists():
            app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            if path.startswith("api/"):
                raise HTTPException(404, "Không tìm thấy.")
            f = (dist / path).resolve()
            if path and f.is_file() and dist.resolve() in f.parents:
                return FileResponse(f)
            return FileResponse(dist / "index.html")

    return app


def get_app() -> FastAPI:
    return create_app()
