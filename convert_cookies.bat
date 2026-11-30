@echo off
chcp 65001 >nul
cd /d "%~dp0"

if exist "venv\Scripts\python.exe" (
    set PY=venv\Scripts\python.exe
) else (
    set PY=python
)

if "%~1"=="" (
    echo 用法: 把 JSON Cookie 文件拖到这个 bat 上
    echo 或: convert_cookies.bat cookies\x_cookies.json
    echo.
    set /p SRC=请输入 JSON Cookie 文件路径: 
) else (
    set SRC=%~1
)

"%PY%" cookie_convert.py "%SRC%"
echo.
pause
