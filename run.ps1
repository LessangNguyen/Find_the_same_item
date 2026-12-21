# Chạy web một lệnh: .\run.ps1   (cổng mặc định 8000; đổi bằng -Port)
param([int]$Port = 8000)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path ".venv")) {
    Write-Host "Tạo virtualenv..."
    $py = if (Get-Command py -ErrorAction SilentlyContinue) { "py -3.10" } else { "python" }
    Invoke-Expression "$py -m venv .venv"
    & .\.venv\Scripts\python -m pip install -U pip
    & .\.venv\Scripts\pip install -r requirements.txt
}
if (-not (Test-Path "artifacts\index")) {
    Write-Host "Chưa có dữ liệu/index. Chạy pipeline (tải dataset, embedding, index)..."
    & .\.venv\Scripts\python scripts\ingest_hf.py
    $m = "siglip2"
    if (Test-Path ".env") { $l = Select-String -Path .env -Pattern "^EMBEDDER=(.+)$"; if ($l) { $m = $l.Matches[0].Groups[1].Value } }
    & .\.venv\Scripts\python scripts\build_embeddings.py --model $m
    & .\.venv\Scripts\python scripts\build_index.py --model $m
}
if (-not (Test-Path "frontend\dist\index.html")) {
    Write-Host "Build frontend..."
    Push-Location frontend; npm install; npm run build; Pop-Location
}
Write-Host "Mở http://localhost:$Port"
& .\.venv\Scripts\python -m uvicorn backend.app.main:get_app --factory --host 127.0.0.1 --port $Port
