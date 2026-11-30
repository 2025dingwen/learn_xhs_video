@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1

set PY=venv\Scripts\python.exe
set PYW=venv\Scripts\pythonw.exe

if not exist "%PY%" (
    echo Creating venv ...
    python -m venv venv
    if errorlevel 1 (
        echo Failed to create venv. Install Python 3.10+ first.
        pause
        exit /b 1
    )
    "%PY%" -m pip install --upgrade pip -q
    "%PY%" -m pip install -r requirements.txt -q
    "%PY%" -m playwright install chromium
    goto launch
)

"%PY%" -c "import yt_dlp, requests, browser_cookie3, curl_cffi, playwright" 2>nul
if errorlevel 1 (
    echo Installing missing dependencies ...
    "%PY%" -m pip install -r requirements.txt -q
    "%PY%" -m playwright install chromium
)

:launch
start "" "%PYW%" app_gui.py
if errorlevel 1 (
    echo GUI failed to start, trying console mode ...
    "%PY%" app_gui.py
)
