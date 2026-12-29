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

Ghép hai nguồn theo `id` (ép về `int`):
- Ảnh + `gender`, `masterCategory`, `subCategory`: [`ceyda/fashion-products-small`](https://huggingface.co/datasets/ceyda/fashion-products-small) (42.700 ảnh)
- `articleType`, `baseColour`, `productDisplayName`, `season`, `year`, `usage`: [`ashraq/fashion-product-images-small`](https://huggingface.co/datasets/ashraq/fashion-product-images-small)

Bản ghi không ghép được bị bỏ (274 bản ghi), không tự bịa metadata → còn **42.426** sản phẩm sạch (30 danh mục, gộp nhóm < 50 ảnh vào `Others`).

**Giấy phép:** dataset gốc trên Kaggle (*Fashion Product Images Dataset*, Param Aggarwal) ghi CC0 1.0 (public domain); trang Hugging Face của hai bản thu nhỏ không nêu giấy phép riêng. Hãy tự kiểm tra lại điều khoản trước khi dùng cho mục đích thương mại. Model: SigLIP2 (Apache-2.0), CLIP (MIT), DINOv2 (Apache-2.0), U2Net/`rembg` (Apache-2.0 / MIT).

## Kết quả đánh giá

Chia 2 tập **không trùng nhau**, phân tầng theo danh mục (seed 42): **validation 500** để chọn model & quyết định xoá nền; **test 500** chạy một lần duy nhất. Chính ảnh query và các bản gần trùng (dHash Hamming ≤ 4) bị loại khỏi kết quả và khỏi `R` khi tính mAP.

| Model (validation, 500 query) | P@5 | P@10 | mAP@10 | Tổng/query |
|---|---|---|---|---|
| **SigLIP2 base (mặc định)** | 0.874 | 0.857 | 0.821 | 13.2 ms |
| DINOv2 base | 0.835 | 0.818 | 0.778 | 16.0 ms |
| CLIP B/32 | 0.793 | 0.771 | 0.714 | 12.5 ms |

Trên tập **test** (500 query, `siglip2`): **P@5 = 0.877 | P@10 = 0.864 | mAP@10 = 0.823**.

**Xoá nền (`rembg`/U2Net):** trên ảnh query ghép vào nền ngẫu nhiên, xoá nền cải thiện mAP@10 trên validation từ 0.777 → **0.799** (test: 0.757 → 0.762) nên được bật mặc định (`REMOVE_BG_DEFAULT=true` trong `.env`, tắt/bật ngay trên UI). Model U2Net tải về `artifacts/u2net/` (`U2NET_HOME`). Chi tiết và ảnh ví dụ trong [EVALUATION.md](EVALUATION.md).

## Đánh giá ảnh chụp thực tế

Đặt ảnh chụp thật vào `data/real_photos/` (chia thư mục con theo `articleType`, hoặc tạo `labels.csv` gồm `filename,article_type`) rồi chạy:

```powershell
.\.venv\Scripts\python scripts\eval_real_photos.py --list-types   # xem danh sách nhãn
.\.venv\Scripts\python scripts\eval_real_photos.py                # so sánh có/không xoá nền
```

Nếu thư mục trống, script sẽ thông báo và bỏ qua. Kết quả lưu tại `artifacts/real_photos/`.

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
