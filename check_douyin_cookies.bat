@echo off
chcp 65001 >nul
cd /d "%~dp0"

if exist "venv\Scripts\python.exe" (
    set PY=venv\Scripts\python.exe
) else (
    set PY=python
)

if "%~1"=="" (
    set FILE=cookies\www.douyin.com_cookies.txt
    if not exist "%FILE%" set FILE=cookies\douyin_cookies.txt
) else (
    set FILE=%~1
)

echo Checking: %FILE%
"%PY%" -c "from pathlib import Path; from cookies_validator import summarize_cookies, validate_douyin_cookies; p=Path(r'%FILE%'); print('exists', p.is_file()); validate_douyin_cookies(p); s=summarize_cookies(p); print('OK total', s['total'], 'douyin', s['douyin_count']); print('names', s['douyin_names'][:10])"
echo.
pause
