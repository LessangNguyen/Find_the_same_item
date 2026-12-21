# Tìm sản phẩm bằng hình ảnh

Web app tìm sản phẩm thời trang tương tự từ một ảnh: upload (kéo thả / chọn file / dán Ctrl+V), cắt vùng cần tìm, chọn danh mục hoặc để **Tự động**, nhận về các sản phẩm giống nhất.

- Embedding ảnh bằng **SigLIP2** (mặc định, chọn theo kết quả đánh giá), CLIP hoặc DINOv2
- Tìm kiếm bằng **FAISS** (`IndexFlatIP`, cosine trên vector L2-norm), một index mỗi danh mục + index `all`
- Backend **FastAPI** + SQLite; frontend **React + Vite + TypeScript + Tailwind** do FastAPI phục vụ chung một cổng
- Chạy hoàn toàn cục bộ, không API key, không dịch vụ trả phí

## Kiến trúc

```mermaid
flowchart LR
  U[Trình duyệt React] -- "POST /api/search (ảnh)" --> A[FastAPI]
  A --> P["Tiền xử lý: EXIF, RGB, resize (cùng hàm với kho)"]
  P --> E["Embedder (SigLIP2/CLIP/DINOv2) + L2-norm"]
  E -->|"auto: 20 láng giềng, bỏ phiếu theo cosine"| I[(FAISS: all)]
  I -->|danh mục đoán được| C[(FAISS: từng danh mục)]
  E -->|danh mục chọn tay| C
  C --> D[(SQLite: thông tin sản phẩm)]
  D --> A --> U
```

```
backend/app/   config, db, imageio (EXIF/hash/thumbnail), embedder, indexing, search, main (API)
frontend/      React + Vite + TS + Tailwind (build ra frontend/dist)
scripts/       ingest_hf.py, ingest_folder.py, build_embeddings.py, build_index.py, evaluate.py
tests/         pytest
data/          ảnh, thumbnail, products.db        (không commit)
artifacts/     embedding, FAISS index, kết quả đánh giá (không commit)
```

## Cài đặt và chạy

Yêu cầu: Python 3.10+ (đã thử 3.10), Node 18+, ~5 GB đĩa trống; GPU NVIDIA tuỳ chọn (tự phát hiện CUDA/MPS, không có thì chạy CPU).

**Một lệnh:**

```powershell
.\run.ps1          # Windows
```
```bash
./run.sh           # Linux/macOS
```

Lần đầu script tự tạo `.venv`, cài thư viện, tải dataset, tính embedding (~6 phút với SigLIP2 trên RTX 3060; CPU sẽ lâu hơn nhiều), build index và frontend; sau đó mở http://localhost:8000.

Từng bước thủ công:

```powershell
python -m venv .venv; .\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python scripts\ingest_hf.py --limit 2000    # chạy thử nhỏ (bỏ --limit để chạy full, thêm --reset để làm lại)
.\.venv\Scripts\python scripts\build_embeddings.py --model siglip2
.\.venv\Scripts\python scripts\build_index.py --model siglip2
cd frontend; npm install; npm run build; cd ..
.\.venv\Scripts\python -m uvicorn backend.app.main:get_app --factory --port 8000
```

> `requirements.txt` ghim torch bản CUDA 12.1 (`--extra-index-url`). Máy không có GPU NVIDIA: cài `torch==2.5.1 torchvision==0.20.1` từ `https://download.pytorch.org/whl/cpu`.

Đổi model: sửa `EMBEDDER=siglip2|clip|dinov2` trong `.env`, rồi chạy lại `build_embeddings.py` + `build_index.py` cho model đó. Phát triển frontend: `cd frontend; npm run dev` (proxy sang cổng 8000).

Docker: có `Dockerfile` và `docker-compose.yml` (**chưa được test** vì máy phát triển không có Docker).

## API

| Method | Đường dẫn | Mô tả |
|---|---|---|
| GET | `/api/health` | Trạng thái, model, thiết bị, số sản phẩm |
| GET | `/api/categories` | Danh mục kèm số lượng |
| POST | `/api/search` | multipart: `file`, `category` (mặc định `auto`), `top_k` (20, tối đa 50) |
| GET | `/api/products?page=&page_size=&category=&gender=&colour=` | Danh sách phân trang |
| GET | `/api/products/{id}` | Chi tiết |
| GET | `/api/products/{id}/similar` | Sản phẩm tương tự |

Chế độ `auto`: tìm 20 láng giềng gần nhất trên index `all`, bỏ phiếu có trọng số (trọng số = cosine) để đoán danh mục, rồi tìm trong danh mục đó. Phản hồi gồm danh mục đoán được và tỷ lệ phiếu. Điểm trả về là **cosine similarity**, không phải độ chính xác. Chỉ nhận JPG/PNG/WEBP ≤ 10 MB; ảnh upload không được lưu.

## Thêm sản phẩm của riêng bạn

Chuẩn bị thư mục ảnh và CSV (UTF-8, có header). Bắt buộc: `filename`, `category`. Tuỳ chọn: `id, name, article_type, colour, gender, season, year, usage`.

```csv
filename,category,name,colour,gender
ao1.jpg,Topwear,Áo thun trắng,White,Men
giay1.jpg,Shoes,Giày chạy bộ,Black,Women
```

```powershell
.\.venv\Scripts\python scripts\ingest_folder.py --images my_photos --csv my_products.csv --rebuild
```

`--rebuild` tính embedding cho sản phẩm mới (các chunk cũ được tái sử dụng) và build lại index. Khởi động lại server để nạp index mới. Ảnh hỏng hoặc trùng sẽ bị bỏ qua.

## Dữ liệu

Dataset: [`ashraq/fashion-product-images-small`](https://huggingface.co/datasets/ashraq/fashion-product-images-small) (bản thu nhỏ của *Fashion Product Images Dataset*, Param Aggarwal, Kaggle; dữ liệu gốc từ Myntra). Dự án dùng dataset này thay vì `ceyda/fashion-products-small` vì dataset đó thiếu cột `articleType`, màu và tên sản phẩm (xem `DECISIONS.md`).

Làm sạch: 44.072 → **43.294** ảnh (loại ảnh hỏng, thiếu nhãn, trùng theo hash điểm ảnh). Danh mục = `subCategory`, nhóm dưới 50 ảnh gộp vào `Others` → 30 danh mục.

**Giấy phép:** dataset gốc trên Kaggle ghi giấy phép CC0 1.0 (public domain); trang Hugging Face của bản thu nhỏ không nêu giấy phép riêng. Hãy tự kiểm tra lại điều khoản trước khi dùng cho mục đích thương mại. Ảnh thuộc sản phẩm của các thương hiệu tương ứng. Model: SigLIP2 (Apache-2.0), CLIP (MIT), DINOv2 (Apache-2.0).

## Kết quả đánh giá

1000 ảnh query phân tầng (seed 42), tìm trên toàn bộ 43.294 ảnh, đúng = cùng `articleType`, loại chính query (chi tiết, bảng độ bền và ảnh ví dụ trong [EVALUATION.md](EVALUATION.md)):

| Model | P@5 | P@10 | mAP@10 | Tổng/query |
|---|---|---|---|---|
| **SigLIP2 base (mặc định)** | 0.866 | 0.854 | 0.814 | 12.7 ms |
| DINOv2 base | 0.840 | 0.825 | 0.780 | 15.8 ms |
| CLIP B/32 | 0.804 | 0.796 | 0.742 | 8.9 ms |

Đo trên RTX 3060 (fp16).

## Hạn chế

- Kho chỉ là thời trang (Myntra), ảnh nền trắng; ảnh chụp đời thực, nền phức tạp, nhiều món đồ cùng lúc sẽ kém hơn — nên dùng công cụ cắt vùng.
- Số liệu đánh giá dùng query lấy từ chính kho; nhãn `articleType` làm các loại gần nghĩa bị tính sai.
- `IndexFlatIP` là tìm kiếm chính xác, vừa đủ cho ~43k ảnh; hàng triệu ảnh cần IVF/HNSW.
- Danh mục `Others` gộp nhiều loại khác nhau; chế độ Tự động có thể đoán sai danh mục với ảnh mơ hồ (thông tin tỷ lệ phiếu được hiển thị).
- Trên Windows phải đặt `KMP_DUPLICATE_LIB_OK=TRUE` (đã làm trong code) vì torch và faiss cùng nạp OpenMP.
- Docker chưa được test. Chưa có xác thực người dùng; không dùng nguyên trạng để public ra Internet.

## Kiểm thử

```powershell
.\.venv\Scripts\python -m pytest -q      # 26 test: preprocessing, search, lọc danh mục, API, file lỗi
cd frontend; npm run build               # kiểm tra TypeScript
```
