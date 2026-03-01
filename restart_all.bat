@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

echo ========================================
echo ClawBody 完全重启脚本
echo ========================================
echo.

echo [1/4] 查找所有 ClawBody 进程...
set FOUND_PIDS=
for /f "tokens=2" %%p in ('wmic process where "commandline like '%%reachy_mini_openclaw%%' and name like '%%python%%'" get processid 2^>nul') do (
    set FOUND_PIDS=!FOUND_PIDS! %%p
    echo   发现进程: %%p
)

if defined FOUND_PIDS (
    echo.
    echo [2/4] 停止所有 ClawBody 进程...
    for %%p in (!FOUND_PIDS!) do (
        taskkill /F /PID %%p >nul 2>&1
        echo   已停止 PID: %%p
    )
    echo.
    echo [3/4] 等待进程完全退出...
    timeout /t 3 /nobreak >nul
) else (
    echo.
    echo [2/4] 没有发现运行中的 ClawBody 进程
)

echo.
echo [4/4] 启动新的 ClawBody 实例...
cd /d C:\Users\Administrator\clawbody
start "ClawBody" cmd /k "title ClawBody && .venv\Scripts\python.exe -m reachy_mini_openclaw.main"

echo.
echo ========================================
echo 重启完成！
echo ========================================
echo.
echo 等待应用启动... (约 15 秒)
timeout /t 5 /nobreak >nul
echo.
echo Web 控制面板: http://localhost:7861
echo.
pause
