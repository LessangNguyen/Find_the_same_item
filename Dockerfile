# syntax=docker/dockerfile:1
# CHƯA ĐƯỢC TEST: máy phát triển không có Docker.
FROM node:20-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.10-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 HF_HOME=/app/.hf
COPY requirements.txt .
# Bản CPU của torch cho image nhỏ gọn; bỏ dòng torch/index khỏi requirements.
RUN pip install --no-cache-dir torch==2.5.1 torchvision==0.20.1 --index-url https://download.pytorch.org/whl/cpu \
 && grep -vE '^(torch|torchvision|--extra-index-url)' requirements.txt > req-nontorch.txt \
 && pip install --no-cache-dir -r req-nontorch.txt
COPY backend/ backend/
COPY scripts/ scripts/
COPY --from=web /web/dist frontend/dist
# data/ và artifacts/ được mount từ ngoài (volume), xem docker-compose.yml
EXPOSE 8000
CMD ["uvicorn", "backend.app.main:get_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
