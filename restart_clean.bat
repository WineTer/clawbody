@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

echo ========================================
echo ClawBody 强制重启脚本 (PowerShell)
echo ========================================
echo.

echo [1/4] 使用 PowerShell 查找所有 ClawBody 进程...
for /f "tokens=2" %%p in ('powershell -Command "Get-Process python | Where-Object { $_.CommandLine -like '*reachy_mini_openclaw*'} | Select-Object -ExpandProperty Id" 2^>nul') do (
    echo   发现 ClawBody 进程: %%p
    taskkill /F /PID %%p >nul 2>&1
    if !errorlevel! equ 0 (
        echo   ✓ 已停止 PID: %%p
    ) else (
        echo   × 无法停止 PID: %%p
    )
)

echo.
echo [2/4] 等待进程完全退出...
timeout /t 3 /nobreak >nul

echo.
echo [3/4] 检查端口 7861...
netstat -ano | findstr :7861 | findstr LISTENING >nul
if !errorlevel! equ 0 (
    echo   ⚠ 端口 7861 仍被占用，尝试查找进程...
    for /f "tokens=5" %%a in ('netstat -ano ^| findstr :7861 ^| findstr LISTENING') do (
        echo   强制停止占用端口的进程: %%a
        taskkill /F /PID %%a >nul 2>&1
    )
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
