# PROGRESS

## Đã xong (tất cả giai đoạn)
- GĐ0 khảo sát + PLAN/DECISIONS; GĐ1 ingest full: 44.072 -> 43.294 ảnh sạch, 30 danh mục
- GĐ2 embedding + FAISS cho 3 model (index đủ 43.294 vector)
- GĐ3 đánh giá thật -> EVALUATION.md, chọn SigLIP2 (.env EMBEDDER=siglip2)
- GĐ4 backend, GĐ5 frontend, GĐ6: 26 pytest pass, build TS sạch, E2E trình duyệt (Edge headless qua Playwright, scripts/e2e_browser.py) pass, screenshot trong docs/
- GĐ7 run.ps1, run.sh, Dockerfile, docker-compose.yml, README.md

## Chưa kiểm chứng
- Docker (máy không có Docker), run.sh (Windows), run.ps1 chưa chạy từ môi trường trống (đã chạy từng bước thủ công)
