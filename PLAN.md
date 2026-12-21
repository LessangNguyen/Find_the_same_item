# PLAN

## Khảo sát máy (Giai đoạn 0)
- Windows 11 (10.0.22631), RAM 15.8 GB, GPU NVIDIA RTX 3060 (CUDA), đĩa K: trống ~151 GB
- Python 3.13 (mặc định) và 3.10 -> dùng 3.10 cho venv (tương thích tốt nhất với torch CUDA + faiss-cpu)
- Node v24.13, npm 11.6, git 2.52; không có Docker (Dockerfile sẽ ghi "chưa test")

## Các giai đoạn
0. Khảo sát, khung dự án, git
1. Dữ liệu: tải dataset HF, làm sạch, SQLite, thumbnail (`scripts/ingest_hf.py --limit`)
2. Embedder (SigLIP2 / CLIP / DINOv2), FAISS theo danh mục + all
3. Đánh giá, chọn model, EVALUATION.md
4. Backend FastAPI
5. Frontend React+Vite+TS+Tailwind
6. Kiểm thử (pytest, build, browser, screenshot)
7. Đóng gói (run.ps1/run.sh, Docker, README)
