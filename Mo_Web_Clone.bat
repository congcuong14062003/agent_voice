@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "VOICE_CLONE_PORT=8766"
set "VOICE_WEB_PASSWORD="
if not exist ".venv\Scripts\python.exe" (
  echo Please run Mo_Tool.bat first to set up the Studio environment.
  pause
  exit /b 1
)
echo Open http://127.0.0.1:8766 in Chrome or Edge. Keep this window open.
".venv\Scripts\python.exe" "web\clone_local.py"
if errorlevel 1 pause
