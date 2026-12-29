# EVALUATION

## Thiết lập

- Kho ảnh: **42426** sản phẩm đã làm sạch, 141 articleType.
- Hai tập query **không trùng nhau**, phân tầng theo danh mục, seed 42: **validation 500** (chọn model, tham số, quyết định xoá nền) và **test 500** (chạy đúng một lần để báo cáo).
- Tìm trên index `all` (FAISS IndexFlatIP, cosine). Loại khỏi kết quả **chính ảnh query và các bản gần trùng** (dHash Hamming ≤ 4; trung bình 29.54 bản/query); các ảnh này cũng không được tính vào số ảnh liên quan khi tính mAP.
- Đúng = cùng `articleType`. mAP@10 chuẩn hoá bằng min(10, số ảnh liên quan còn lại trong kho).
- Thiết bị: cuda (fp16 trên CUDA). Mọi số liệu là số đo thật từ `scripts/evaluate.py`.

## Ghép dữ liệu

Ảnh lấy từ `ceyda/fashion-products-small`; articleType, baseColour, productDisplayName lấy từ `ashraq/fashion-product-images-small`, ghép theo `id` (ép về int).

| Bước | Số bản ghi |
|---|---|
| tổng ảnh đọc | 42700 |
| ghép được theo id | 42426 |
| không ghép được (bỏ) | 274 |
| thiếu nhãn (bỏ) | 0 |
| subCategory mâu thuẫn (bỏ) | 0 |
| ảnh hỏng (bỏ) | 0 |
| trùng (bỏ) | 0 |
| đã lưu | 42426 |
| **Kho cuối cùng** | **42426** |

## Validation: query sạch

| Model | Dim | P@5 | P@10 | mAP@10 | Embed (ms/ảnh) | FAISS (ms) | Tổng (ms) |
|---|---|---|---|---|---|---|---|
| google/siglip2-base-patch16-224 | 768 | 0.874 | 0.857 | 0.821 | 7.2 | 5.95 | 13.2 |
| openai/clip-vit-base-patch32 | 512 | 0.793 | 0.771 | 0.714 | 8.5 | 4.05 | 12.5 |
| facebook/dinov2-base | 768 | 0.835 | 0.818 | 0.778 | 10.1 | 5.97 | 16.0 |

## Validation: độ bền (query bị biến đổi)

Cắt ngẫu nhiên giữ 60–85% mỗi cạnh; đổi độ sáng (×0.5–0.75 hoặc ×1.3–1.6); xoay ±15°.

| Model | Biến đổi | P@5 | P@10 | mAP@10 |
|---|---|---|---|---|
| google/siglip2-base-patch16-224 | không (gốc) | 0.874 | 0.857 | 0.821 |
| google/siglip2-base-patch16-224 | cắt ngẫu nhiên | 0.854 | 0.839 | 0.798 |
| google/siglip2-base-patch16-224 | đổi độ sáng | 0.855 | 0.837 | 0.796 |
| google/siglip2-base-patch16-224 | xoay nhẹ | 0.864 | 0.851 | 0.814 |
| openai/clip-vit-base-patch32 | không (gốc) | 0.793 | 0.771 | 0.714 |
| openai/clip-vit-base-patch32 | cắt ngẫu nhiên | 0.744 | 0.726 | 0.665 |
| openai/clip-vit-base-patch32 | đổi độ sáng | 0.742 | 0.725 | 0.662 |
| openai/clip-vit-base-patch32 | xoay nhẹ | 0.790 | 0.765 | 0.709 |
| facebook/dinov2-base | không (gốc) | 0.835 | 0.818 | 0.778 |
| facebook/dinov2-base | cắt ngẫu nhiên | 0.825 | 0.803 | 0.755 |
| facebook/dinov2-base | đổi độ sáng | 0.831 | 0.809 | 0.767 |
| facebook/dinov2-base | xoay nhẹ | 0.834 | 0.814 | 0.770 |

## Model được chọn: `siglip2` (google/siglip2-base-patch16-224)

Chọn theo mAP@10 trên **validation**. Ghi vào `.env` (`EMBEDDER=...`); đổi model cần build lại embedding + index.

## Xoá nền (rembg/U2Net) – validation

Query là ảnh sản phẩm được **ghép vào nền ngẫu nhiên** (màu đơn sắc, gradient, nhiễu, cắt từ ảnh sản phẩm khác; tỷ lệ/vị trí ngẫu nhiên). Mặt nạ lấy bằng ngưỡng màu nền nên chỉ dùng được 278/500 query (ảnh có nền đồng nhất). Model: `siglip2`.

| Cách xử lý query | P@5 | P@10 | mAP@10 |
|---|---|---|---|
| Ảnh gốc (mốc tham chiếu) | 0.862 | 0.851 | 0.814 |
| Ghép nền, KHÔNG xoá nền | 0.835 | 0.821 | 0.777 |
| Ghép nền + XOÁ NỀN | 0.844 | 0.836 | 0.799 |

Chi phí xoá nền: ~233 ms/ảnh (CPU, onnxruntime).

**Quyết định:** xoá nền TỐT HƠN trên validation → `REMOVE_BG_DEFAULT=true` (luôn có thể bật/tắt bằng checkbox “Xoá nền” trên giao diện).

![xoá nền: gốc | ghép nền | sau xoá nền](docs/bg_removal_examples.jpg)

*Lưu ý: ảnh trong kho nền trắng, query ghép nền nhân tạo; số này không thay thế việc thử trên ảnh chụp thật (xem `scripts/eval_real_photos.py`).*

## Test (500 query, chạy một lần) – `siglip2`

| Điều kiện | P@5 | P@10 | mAP@10 |
|---|---|---|---|
| Query sạch | 0.877 | 0.864 | 0.823 |
| Cắt ngẫu nhiên | 0.860 | 0.852 | 0.810 |
| Đổi độ sáng | 0.872 | 0.861 | 0.822 |
| Xoay nhẹ | 0.874 | 0.862 | 0.822 |
| Ghép nền, không xoá nền (n=289) | 0.815 | 0.803 | 0.757 |
| Ghép nền + xoá nền (n=289) | 0.821 | 0.812 | 0.762 |

## Ví dụ (lấy từ validation)

Viền xanh dương = query, xanh lá = đúng articleType, đỏ = sai (4 ví dụ đúng, 4 ví dụ sai).

**Đúng (cả 5 kết quả đúng):**

![đúng](docs/eval_examples_correct.jpg)

**Sai (≤1/5 đúng):**

![sai](docs/eval_examples_wrong.jpg)

## Nhận xét

- **SigLIP2 thắng ở mọi chỉ số** trên validation (mAP@10 = 0,821) và chịu cắt/đổi sáng tốt nhất (giảm ~2–2,5 điểm); CLIP B/32 giảm ~5 điểm; DINOv2 đứng giữa và chậm nhất (10,1 ms/ảnh).
- Trên tập **test 500 query** (chạy một lần), SigLIP2 đạt **P@5 = 0,877 | P@10 = 0,864 | mAP@10 = 0,823**, gần khớp với validation (0,874 / 0,857 / 0,821) — không có dấu hiệu overfit.
- **Loại bản gần trùng**: trung bình 29,54 bản/query (val) và 21,50 bản/query (test) có dHash Hamming ≤ 4 bị loại khỏi kết quả và khỏi tập liên quan `R`.
- **Xoá nền (`rembg`/U2Net)**: trên validation, ghép nền ngẫu nhiên làm mAP@10 giảm từ 0,814 xuống 0,777; xoá nền kéo lại lên **0,799** (+2,2 điểm) → bật mặc định (`REMOVE_BG_DEFAULT=true`). Trên test cũng cải thiện tương tự (0,757 → 0,762; P@10: 0,803 → 0,812). Chi phí ~233 ms/ảnh trên CPU (`onnxruntime`).
- Độ trễ tìm kiếm (không tính `rembg`) trên RTX 3060 fp16 là ~13,2 ms/query.
- Hạn chế: dù đã dùng ảnh ghép nền, đây vẫn là nền nhân tạo; cần kiểm chứng thêm bằng ảnh chụp ngoài đời qua `scripts/eval_real_photos.py`. Nhãn đúng dựa trên `articleType` nên các loại gần nghĩa (vd. `Casual Shoes` vs `Sports Shoes`) vẫn bị tính sai.
