@echo off
chcp 65001 >nul
cd /d "%~dp0"

if exist "venv\Scripts\python.exe" (
    set PY=venv\Scripts\python.exe
) else (
    set PY=python
)

echo Updating yt-dlp to latest (required for Douyin)...
"%PY%" -m pip install -U pip
"%PY%" -m pip install -U "yt-dlp[default]"
echo.
"%PY%" -m yt_dlp --version
echo.
echo If Douyin still fails, cookies must be exported FROM douyin.com:
echo   cookies\douyin_cookies.txt
pause
