@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist ".venv\Scripts\python.exe" (
    where py >nul 2>&1
    if errorlevel 1 goto needpython
    py -3.12 -m venv ".venv"
    if errorlevel 1 goto needpython
)
if not exist ".venv\installed-v2" (
    echo Installing VieNeu-TTS. This may take several minutes.
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto installfailed
    type nul > ".venv\installed-v2"
)
".venv\Scripts\python.exe" "tao_giong.py" %*
if errorlevel 1 pause
exit /b

:needpython
echo Install Python 3.12 64-bit from python.org, with the Python Launcher and Tcl/Tk.
pause
exit /b 1

:installfailed
echo Installation did not finish. Check the error above and try again.
pause
exit /b 1
