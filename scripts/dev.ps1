# Start the backend (port 8000) and the Vite dev server (port 5173) in two windows (Windows).
$root = Split-Path -Parent $PSScriptRoot
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root'; .\.venv\Scripts\lifesynth.exe serve"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root'; npm --prefix frontend run dev"
Write-Host "Backend: http://localhost:8000   Frontend (dev): http://localhost:5173"
