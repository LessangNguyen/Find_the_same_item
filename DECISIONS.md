# DECISIONS

1. **Thư mục dự án**: `K:\Find_the_same_item` (theo yêu cầu người dùng), coi như workspace.
2. **Python 3.10** cho `.venv` (máy có 3.10 và 3.13; 3.10 tương thích tốt nhất với torch CUDA 12.1 + faiss-cpu).
3. **Dataset**: đã đọc schema thật qua HF datasets-server.
   - `ceyda/fashion-products-small` (42.700 ảnh) chỉ có cột: filename, link, id, masterCategory, gender, subCategory, image.
     **Không có** articleType, baseColour, tên sản phẩm -> không thể đánh giá theo articleType, không lọc được theo màu, không có tên.
   - `ashraq/fashion-product-images-small` (44.072 ảnh) có đủ: id, gender, masterCategory, subCategory, articleType, baseColour, season, year, usage, productDisplayName.
   - => Dùng **ashraq/fashion-product-images-small** làm dataset chính (đây là phương án dự phòng người dùng cho phép), vì các yêu cầu đánh giá/lọc màu/tên sản phẩm cần các cột này. Cả hai đều là bản con của Fashion Product Images (Kaggle, paramaggarwal), giấy phép ghi trong README.
4. **Danh mục tìm kiếm** = `subCategory`, gộp nhóm < 50 ảnh vào "Others". Nhãn đúng khi đánh giá = `articleType`.
5. **PyTorch** bản CUDA 12.1 (RTX 3060) -> so sánh 3 model trên toàn bộ/tập lớn.
6. **OpenMP**: torch + faiss-cpu tr�n Windows c�ng n?p runtime OpenMP g�y l?i OMP #15 l�m ch?t process ? l?n search d?u. �?t KMP_DUPLICATE_LIB_OK=TRUE trong ackend/app/config.py v� aiss.omp_set_num_threads(1). ��y l� c�ch x? l� ph? bi?n; k?t qu? d� ki?m tra b?ng test + d�nh gi� (s? li?u ?n d?nh).
7. **Test tr�nh duy?t**: c�ng c? browser c?a agent kh�ng k?t n?i du?c Chrome n�n d�ng Playwright + Edge headless c� s?n (scripts/e2e_browser.py).
