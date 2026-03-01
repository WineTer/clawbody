@echo off
setlocal enabledelayedexpansion

echo ========================================
echo ClawBody Smart Restart
echo ========================================
echo.

REM Step 1: Find all clawbody processes
echo [1/4] Finding existing ClawBody processes...
set "PIDS="

for /f "tokens=2" %%a in ('wmic process where "commandline like '%%reachy_mini_openclaw%%'" get processid 2^>nul') do (
    set "PIDS=!PIDS! %%a"
)

if not "!PIDS!"=="" (
    echo Found running instances: !PIDS!
    echo.
    echo [2/4] Stopping existing instances...
    for %%p in (!PIDS!) do (
        taskkill /F /PID %%p >nul 2>&1
        if !errorlevel! equ 0 (
            echo   - Stopped process %%p
        ) else (
            echo   - Process %%p already stopped
        )
    )
    echo.
    echo [3/4] Waiting for processes to fully terminate...
    timeout /t 3 /nobreak >nul
) else (
    echo No existing instances found.
)

echo.
echo [4/4] Starting new instance...
cd /d C:\Users\Administrator\clawbody
start "ClawBody" cmd /k "title ClawBody && .venv\Scripts\python.exe -m reachy_mini_openclaw.main"

echo.
echo ========================================
echo Restart complete!
echo Only ONE instance should be running.
echo ========================================
echo.
timeout /t 3 /nobreak >nul
