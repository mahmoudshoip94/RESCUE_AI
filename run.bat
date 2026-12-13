@echo off
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  echo ERROR: Python was not found on PATH.
  echo Install Python 3.10 or newer and enable "Add Python to PATH".
  pause
  exit /b 1
)

python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"
if errorlevel 1 (
  echo ERROR: Python 3.10 or newer is required.
  python --version
  pause
  exit /b 1
)

echo Starting backend at http://127.0.0.1:8000
start "Disaster Rescue Backend - 8000" cmd /k "cd /d ""%~dp0"" && python -m backend.app"

echo Starting frontend at http://127.0.0.1:3000
start "Disaster Rescue Frontend - 3000" cmd /k "cd /d ""%~dp0frontend"" && python -m http.server 3000 --bind 127.0.0.1"

echo Both startup commands were launched in separate terminal windows.
echo Open http://127.0.0.1:3000 after the servers report that they are listening.
endlocal
