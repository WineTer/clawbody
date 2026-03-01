@echo off
chcp 65001 >nul
echo ========================================
echo ClawBody 简单重启脚本
echo ========================================
echo.

echo [1/3] 查找并停止占用端口 7861 的进程...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :7861 ^| findstr LISTENING') do (
    echo   发现进程 PID: %%a
    taskkill /F /PID %%a >nul 2>&1
    if errorlevel 1 (
        echo   ⚠ 停止失败，可能需要管理员权限
    ) else (
        echo   ✅ 已停止 PID: %%a
    )
)

echo.
echo [2/3] 等待 3 秒...
timeout /t 3 /nobreak >nul

echo.
echo [3/3] 启动 ClawBody...
cd /d C:\Users\Administrator\clawbody
start "ClawBody" cmd /k "title ClawBody && .venv\Scripts\python.exe -m reachy_mini_openclaw.main"

echo.
echo ========================================
echo 重启完成！
echo ========================================
echo.
echo Web 控制面板将在几秒后可用:
echo http://localhost:7861
echo.
echo 此窗口将自动关闭，ClawBody 在新窗口中运行...
timeout /t 2 /nobreak >nul
