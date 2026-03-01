@echo off
chcp 65001 >nul
echo ========================================
echo ClawBody 依赖检查工具
echo ========================================
echo.

cd /d C:\Users\Administrator\clawbody

echo [1/3] 检查虚拟环境...
if not exist ".venv\Scripts\python.exe" (
    echo   ❌ 虚拟环境不存在！
    echo   请先运行: uv sync
    echo.
    pause
    exit /b 1
)
echo   ✅ 虚拟环境存在
echo.

echo [2/3] 检查关键依赖包...
echo.

set MISSING=0

REM 检查每个关键依赖
for %%P in (
    "reachy_mini"
    "openai"
    "websockets"
    "gradio"
    "ultralytics"
    "supervision"
    "sounddevice"
    "soundfile"
    "opencv-python"
    "edge-tts"
    "httpx"
    "volcengine"
) do (
    .venv\Scripts\python.exe -c "import %%~P; print('  ✅ %%~P')" 2>nul
    if errorlevel 1 (
        echo   ❌ %%~P - 缺失！
        set MISSING=1
    )
)

echo.
if %MISSING%==1 (
    echo ❌ 发现缺失的依赖包！
    echo.
    echo 安装步骤：
    echo 1. 运行: uv sync
    echo 2. 如果 reachy_mini 缺失，运行:
    echo    .venv\Scripts\pip.exe install git+https://github.com/pollen-robotics/reachy_mini.git
    echo.
) else (
    echo ✅ 所有依赖包都已安装！
    echo.
)

echo [3/3] 检查主模块导入...
.venv\Scripts\python.exe -c "import reachy_mini_openclaw.main; print('  ✅ reachy_mini_openclaw.main 可以导入')" 2>nul
if errorlevel 1 (
    echo   ❌ reachy_mini_openclaw.main 导入失败
    set MISSING=1
)

echo.
echo ========================================
if %MISSING%==0 (
    echo ✅ 所有检查通过！依赖完整。
    echo.
    echo 如果手动启动仍然失败，可能是：
    echo 1. 环境变量问题
    echo 2. 配置文件问题 (.env)
    echo 3. 端口被占用 (7861)
) else (
    echo ❌ 发现问题，请按照上述提示修复。
)
echo ========================================
echo.
pause
