# EVALUATION

- Kho ảnh: **43294** sản phẩm (đã làm sạch), 141 articleType.
- Query: **1000** ảnh, seed=42, phân tầng theo danh mục (subCategory gộp).
- Tìm trên index `all` (FAISS IndexFlatIP, cosine), loại chính ảnh query khỏi kết quả.
- Đúng = cùng `articleType` (nhãn mịn hơn nhãn danh mục dùng để lọc).
- mAP@10: AP chuẩn hoá bằng min(10, số ảnh liên quan trong kho).
- Thiết bị: cuda (GPU, fp16 trên CUDA). Số liệu dưới đây là số đo thật từ `scripts/evaluate.py`.

## Kết quả trên query sạch

| Model | Dim | P@5 | P@10 | mAP@10 | Embed (ms/ảnh) | FAISS (ms) | Tổng (ms) |
|---|---|---|---|---|---|---|---|
| google/siglip2-base-patch16-224 | 768 | 0.866 | 0.854 | 0.814 | 6.2 | 6.51 | 12.7 |
| openai/clip-vit-base-patch32 | 512 | 0.804 | 0.796 | 0.742 | 4.7 | 4.14 | 8.9 |
| facebook/dinov2-base | 768 | 0.840 | 0.825 | 0.780 | 9.6 | 6.27 | 15.8 |

## Độ bền (query bị biến đổi)

Cắt ngẫu nhiên giữ 60–85% mỗi cạnh; đổi độ sáng (×0.5–0.75 hoặc ×1.3–1.6); xoay ±15°.

| Model | Biến đổi | P@5 | P@10 | mAP@10 |
|---|---|---|---|---|
| google/siglip2-base-patch16-224 | không (gốc) | 0.866 | 0.854 | 0.814 |
| google/siglip2-base-patch16-224 | cắt ngẫu nhiên | 0.822 | 0.809 | 0.763 |
| google/siglip2-base-patch16-224 | đổi độ sáng | 0.829 | 0.812 | 0.769 |
| google/siglip2-base-patch16-224 | xoay nhẹ | 0.859 | 0.847 | 0.805 |
| openai/clip-vit-base-patch32 | không (gốc) | 0.804 | 0.796 | 0.742 |
| openai/clip-vit-base-patch32 | cắt ngẫu nhiên | 0.691 | 0.674 | 0.608 |
| openai/clip-vit-base-patch32 | đổi độ sáng | 0.694 | 0.681 | 0.619 |
| openai/clip-vit-base-patch32 | xoay nhẹ | 0.804 | 0.787 | 0.735 |
| facebook/dinov2-base | không (gốc) | 0.840 | 0.825 | 0.780 |
| facebook/dinov2-base | cắt ngẫu nhiên | 0.798 | 0.787 | 0.735 |
| facebook/dinov2-base | đổi độ sáng | 0.803 | 0.789 | 0.740 |
| facebook/dinov2-base | xoay nhẹ | 0.836 | 0.820 | 0.773 |

## Model được chọn: `siglip2` (google/siglip2-base-patch16-224)

Chọn theo mAP@10 trên query sạch. Ghi vào `.env` (`EMBEDDER=...`), có thể đổi bất cứ lúc nào
(cần build lại embedding + index cho model mới: `scripts/build_embeddings.py` rồi `scripts/build_index.py`).

## Ví dụ

Viền xanh dương = query, xanh lá = đúng articleType, đỏ = sai (4 ví dụ đúng, 4 ví dụ sai).

**Ví dụ đúng (cả 5 kết quả đúng):**

![đúng](docs/eval_examples_correct.jpg)

**Ví dụ sai (≤1/5 đúng):**

![sai](docs/eval_examples_wrong.jpg)

## Nhận xét

- **SigLIP2 thắng ở mọi chỉ số** (mAP@10 0,814) và bền nhất khi bị cắt/đổi sáng (giảm ~5 điểm); CLIP B/32 giảm mạnh nhất (~13 điểm khi cắt hoặc đổi sáng). DINOv2 đứng giữa, chậm nhất (9,6 ms/ảnh để embed).
- Cả ba đều chịu xoay ±15° tốt (giảm dưới 1 điểm).
- Độ trễ đo trên RTX 3060, fp16, từng ảnh một; FAISS chạy 1 luồng trên 43.294 vector mất ~4–7 ms. Tổng dưới 16 ms/query, chưa tính I/O HTTP.
- Giới hạn của phép đo: ảnh query lấy từ chính kho (đã loại chính nó), nên các sản phẩm gần như giống hệt nhau trong kho (cùng mẫu, khác góc chụp) làm điểm cao hơn so với ảnh người dùng chụp ngoài đời. Nhãn "đúng" là articleType nên các loại gần nghĩa (vd. Tshirts vs Tops, Casual Shoes vs Sports Shoes) bị tính sai dù trông khá giống – xem ví dụ sai ở trên.
- Máy có GPU nên đánh giá trên toàn bộ kho (không cần tập con 5000 ảnh).
