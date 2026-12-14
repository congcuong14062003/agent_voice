@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "VOICE_HOST=127.0.0.1"
set "PORT=8765"
set "VOICE_WEB_PASSWORD="
if not exist ".venv\Scripts\python.exe" (
  echo Please run Mo_Tool.bat first to set up the existing Voice Studio environment.
  pause
  exit /b 1
)
echo Open http://127.0.0.1:8765 in your browser. Keep this window open.
".venv\Scripts\python.exe" "web\studio_web.py"
if errorlevel 1 pause
