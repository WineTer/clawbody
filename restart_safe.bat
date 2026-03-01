@echo off
echo ClawBody Safe Restart Script
echo ===============================
echo.

echo [1/5] Finding ClawBody process on port 7861...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :7861 ^| findstr LISTENING') do (
    set PID=%%a
    echo    - Found ClawBody process: PID %%a
)

if defined PID (
    echo.
    echo [2/5] Stopping ClawBody (PID %PID%)...
    taskkill /PID %PID% /F
    echo    - ClawBody stopped
) else (
    echo.
    echo [2/5] No ClawBody process found on port 7861
)

echo.
echo [3/5] Waiting for resources to release (3 seconds)...
timeout /t 3 /nobreak >nul

echo.
echo [4/5] Starting ClawBody...
cd /d C:\Users\Administrator\clawbody
uv run python -m reachy_mini_openclaw.main --web-control --no-camera --no-openclaw --web-port 7861

echo.
echo [5/5] ClawBody stopped
