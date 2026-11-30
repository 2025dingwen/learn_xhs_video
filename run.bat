@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1

echo ========================================
echo  小红书视频下载 - 学习版
echo ========================================
echo.

if not exist "venv\Scripts\python.exe" (
    echo [1/4] 创建虚拟环境 venv ...
    python -m venv venv
    if errorlevel 1 (
        echo 创建 venv 失败。请确认已安装 Python 3.10+ 且加入了 PATH。
        pause
        exit /b 1
    )
)

echo [2/4] 升级 pip ...
venv\Scripts\python.exe -m pip install --upgrade pip -q

echo [3/4] 安装依赖 ...
venv\Scripts\python.exe -m pip install "yt-dlp>=2024.1.0" "requests>=2.31.0" "browser-cookie3>=0.19.1"
if errorlevel 1 (
    echo 依赖安装失败，请检查网络或手动运行:
    echo   venv\Scripts\python.exe -m pip install yt-dlp requests
    pause
    exit /b 1
)

echo [4/4] 开始下载 ...
venv\Scripts\python.exe download_video.py %*

echo.
pause
