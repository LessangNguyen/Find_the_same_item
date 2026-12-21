# PROGRESS

## Đã xong
- GĐ0: khảo sát máy, PLAN.md, DECISIONS.md, .gitignore, git init, venv (Py3.10 + torch 2.5.1 CUDA 12.1)
- GĐ1: `scripts/ingest_hf.py` (chạy thử 2000 ảnh OK: 1993 hợp lệ, 7 trùng)
- GĐ2: Embedder 3 model, build_embeddings (checkpoint), build_index; thử với siglip2 trên 2000 ảnh
- GĐ4: backend FastAPI (`backend/app`), GĐ6: 26 pytest pass
- GĐ5: frontend React/Vite/TS/Tailwind, `npm run build` không lỗi TS

## Đang làm
- Smoke test server với dữ liệu thật 2000 ảnh; sau đó ingest FULL + embedding 3 model + đánh giá

## Việc tiếp theo
- Đánh giá (GĐ3) trên full, chọn model, EVALUATION.md
- Test trình duyệt + screenshot (GĐ6), đóng gói run.ps1/run.sh/Docker/README (GĐ7)
