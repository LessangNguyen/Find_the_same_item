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
if (-not (Test-Path "frontend\dist\index.html")) {
    Write-Host "Build frontend..."
    Push-Location frontend; npm install; npm run build; Pop-Location
}
Write-Host "Mở http://localhost:$Port"
& .\.venv\Scripts\python -m uvicorn backend.app.main:get_app --factory --host 127.0.0.1 --port $Port
