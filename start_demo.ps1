# Eco Sentinel — The Fireline | One-Click Demo Launcher (Windows PowerShell)
# Serves the compiled React dashboard (frontend/dist) + FastAPI backend on http://127.0.0.1:8000

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location (Join-Path $RepoRoot "backend")

Write-Host ""
Write-Host "=====================================================" -ForegroundColor DarkYellow
Write-Host "  ECO SENTINEL — THE FIRELINE | LIVE DEMO SERVER" -ForegroundColor Yellow
Write-Host "=====================================================" -ForegroundColor DarkYellow
Write-Host "  Dashboard : http://127.0.0.1:8000/" -ForegroundColor Cyan
Write-Host "  API Docs  : http://127.0.0.1:8000/docs" -ForegroundColor Cyan
Write-Host "  Health    : http://127.0.0.1:8000/health" -ForegroundColor Cyan
Write-Host "  Press Ctrl+C to stop." -ForegroundColor DarkGray
Write-Host ""

Start-Process "http://127.0.0.1:8000/"
python -m uvicorn app.api.main:app --host 127.0.0.1 --port 8000
