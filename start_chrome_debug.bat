@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 将关闭并重启 Chrome（调试模式），用于读取油管登录 Cookie。
echo 请先保存需要的标签页，然后按任意键继续...
pause >nul
taskkill /F /IM chrome.exe >nul 2>&1
timeout /t 2 /nobreak >nul
start "" "C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9222 --remote-allow-origins=* --restore-last-session "https://www.youtube.com/"
echo.
echo Chrome 已启动。请打开要下载的视频确认能播放，然后重新在本程序点下载。
pause
