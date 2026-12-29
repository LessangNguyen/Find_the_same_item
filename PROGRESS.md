# PROGRESS

## Đã xong (tất cả giai đoạn + phần bổ sung)
- GĐ0: khảo sát, RTX 3060 CUDA (`torch==2.5.1+cu121`, `torch.cuda.is_available() == True`), venv Python 3.10
- GĐ1 (cập nhật): ghép `ceyda/fashion-products-small` (ảnh) + `ashraq/fashion-product-images-small` (metadata) theo `id` → 42.426 sản phẩm sạch (bỏ 274 không ghép được), 30 danh mục
- GĐ2: embedding + FAISS cho 3 model (42.426 vector)
- GĐ3 (cập nhật): chia val (500) / test (500) không trùng, loại bản gần trùng (dHash ≤ 4); chọn `siglip2`; so sánh xoá nền (`rembg`, `U2NET_HOME=artifacts/u2net`) trên val → bật mặc định `REMOVE_BG_DEFAULT=true`; chạy `test` 1 lần → `EVALUATION.md`
- GĐ4 & GĐ5 (cập nhật): API `/api/search` nhận `remove_bg`, UI có checkbox "Xoá nền", `npm run build` sạch
- Bổ sung 4: `data/real_photos/` + `scripts/eval_real_photos.py`
- GĐ6 & GĐ7: `pytest`, E2E trình duyệt, `run.ps1`, `run.sh`, `Dockerfile`, `docker-compose.yml`, `README.md`

## Chưa kiểm chứng
- Docker (máy không có Docker), `run.sh` (Windows), `run.ps1` chưa chạy từ môi trường trống
