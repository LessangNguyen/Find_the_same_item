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

<!--COMMENTS-->
