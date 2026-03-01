@echo off
chcp 65001 >nul
echo Starting ClawBody WITHOUT Vision Model (faster startup)...
cd /d C:\Users\Administrator\clawbody

REM Disable local vision for faster startup
set ENABLE_LOCAL_VISION=false

echo.
echo Vision Model: DISABLED (faster startup, ~1GB less RAM)
echo Use start_vision.bat to enable vision features
echo.

start "ClawBody (No Vision)" cmd /k "title ClawBody (No Vision) && set ENABLE_LOCAL_VISION=false && .venv\Scripts\python.exe -m reachy_mini_openclaw.main"

echo ClawBody started in new window (vision disabled)
timeout /t 2
