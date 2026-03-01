@echo off
chcp 65001 >nul
echo.
echo ========================================
echo ClawBody 强制重启
echo ========================================
echo.
echo [1/3] 停止所有 Python 进程...
taskkill /F /IM python.exe >nul 2>&1
echo   已停止所有 Python 进程
echo.
echo [2/3] 等待 5 秒...
timeout /t 5 /nobreak >nul
echo.
echo [3/3] 启动 ClawBody...
cd /d C:\Users\Administrator\clawbody
start "ClawBody" cmd /k "title ClawBody && .venv\Scripts\python.exe -m reachy_mini_openclaw.main"
echo.
echo ========================================
echo 重启完成！等待 15 秒...
timeout /t 15 /nobreak >nul
echo.
echo Web 控制面板: http://localhost:7861
echo.
pause
