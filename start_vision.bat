@echo off
chcp 65001 >nul
echo Starting ClawBody WITH Vision Model...
cd /d C:\Users\Administrator\clawbody

REM Enable local vision
set ENABLE_LOCAL_VISION=true
set LOCAL_VISION_MODEL=HuggingFaceTB/SmolVLM2-500M-Video-Instruct
set VISION_DEVICE=cuda

echo.
echo Vision Model: ENABLED (SmolVLM2-500M)
echo - Startup time: ~40 seconds
echo - RAM usage: ~4GB
echo - GPU VRAM: ~1GB
echo.
echo For faster startup, use start_no_vision.bat
echo.

start "ClawBody (Vision)" cmd /k "title ClawBody (Vision) && set ENABLE_LOCAL_VISION=true && set LOCAL_VISION_MODEL=HuggingFaceTB/SmolVLM2-500M-Video-Instruct && set VISION_DEVICE=cuda && .venv\Scripts\python.exe -m reachy_mini_openclaw.main"

echo ClawBody started in new window (vision enabled)
echo Please wait ~40 seconds for model to load...
timeout /t 3
