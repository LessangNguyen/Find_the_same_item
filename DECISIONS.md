# DECISIONS

1. **ThÆ° má»¥c dá»± Ã¡n**: `K:\Find_the_same_item` (theo yÃªu cáº§u ngÆ°á»i dÃ¹ng), coi nhÆ° workspace.
2. **Python 3.10** cho `.venv` (mÃ¡y cÃ³ 3.10 vÃ  3.13; 3.10 tÆ°Æ¡ng thÃ­ch tá»‘t nháº¥t vá»›i torch CUDA 12.1 + faiss-cpu).
3. **Dataset**: Ä‘Ã£ Ä‘á»c schema tháº­t qua HF datasets-server.
   - `ceyda/fashion-products-small` (42.700 áº£nh) chá»‰ cÃ³ cá»™t: filename, link, id, masterCategory, gender, subCategory, image.
     **KhÃ´ng cÃ³** articleType, baseColour, tÃªn sáº£n pháº©m -> khÃ´ng thá»ƒ Ä‘Ã¡nh giÃ¡ theo articleType, khÃ´ng lá»c Ä‘Æ°á»£c theo mÃ u, khÃ´ng cÃ³ tÃªn.
   - `ashraq/fashion-product-images-small` (44.072 áº£nh) cÃ³ Ä‘á»§: id, gender, masterCategory, subCategory, articleType, baseColour, season, year, usage, productDisplayName.
   - => DÃ¹ng **ashraq/fashion-product-images-small** lÃ m dataset chÃ­nh (Ä‘Ã¢y lÃ  phÆ°Æ¡ng Ã¡n dá»± phÃ²ng ngÆ°á»i dÃ¹ng cho phÃ©p), vÃ¬ cÃ¡c yÃªu cáº§u Ä‘Ã¡nh giÃ¡/lá»c mÃ u/tÃªn sáº£n pháº©m cáº§n cÃ¡c cá»™t nÃ y. Cáº£ hai Ä‘á»u lÃ  báº£n con cá»§a Fashion Product Images (Kaggle, paramaggarwal), giáº¥y phÃ©p ghi trong README.
4. **Danh má»¥c tÃ¬m kiáº¿m** = `subCategory`, gá»™p nhÃ³m < 50 áº£nh vÃ o "Others". NhÃ£n Ä‘Ãºng khi Ä‘Ã¡nh giÃ¡ = `articleType`.
5. **PyTorch** báº£n CUDA 12.1 (RTX 3060) -> so sÃ¡nh 3 model trÃªn toÃ n bá»™/táº­p lá»›n.
6. **OpenMP**: torch + faiss-cpu trï¿½n Windows cï¿½ng n?p runtime OpenMP gï¿½y l?i OMP #15 lï¿½m ch?t process ? l?n search d?u. ï¿½?t KMP_DUPLICATE_LIB_OK=TRUE trong ackend/app/config.py vï¿½ aiss.omp_set_num_threads(1). ï¿½ï¿½y lï¿½ cï¿½ch x? lï¿½ ph? bi?n; k?t qu? dï¿½ ki?m tra b?ng test + dï¿½nh giï¿½ (s? li?u ?n d?nh).
7. **Test trình duy?t**: công c? browser c?a agent không k?t n?i du?c Chrome nên dùng Playwright + Edge headless có s?n (scripts/e2e_browser.py).

8. **Bổ sung & sửa lỗi**: ghép ảnh ceyda/fashion-products-small với metadata shraq/fashion-product-images-small theo id (ép int, bỏ 274 bản ghi không khớp). Đánh giá chia val (500) / test (500), loại bản gần trùng (dHash Hamming <= 4). Xoá nền dùng embg (U2Net lưu tại rtifacts/u2net qua U2NET_HOME); bật mặc định vì mAP@10 trên validation ghép nền tăng từ 0,777 lên 0,799.
