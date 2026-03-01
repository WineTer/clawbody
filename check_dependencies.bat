@echo off
chcp 65001 >nul
echo ========================================
echo ClawBody 依赖检查与自动修复工具
echo ========================================
echo.

cd /d C:\Users\Administrator\clawbody

echo [1/4] 检查虚拟环境...
if not exist ".venv\Scripts\python.exe" (
    echo   ❌ 虚拟环境不存在！
    echo   正在创建虚拟环境并安装依赖...
    echo.
    uv sync
    if errorlevel 1 (
        echo   ❌ uv sync 失败！请检查 uv 是否已安装。
        pause
        exit /b 1
    )
    echo   ✅ 虚拟环境已创建
) else (
    echo   ✅ 虚拟环境存在
)
echo.

echo [2/4] 检查关键依赖包...
echo.

set MISSING=0
set NEED_REACHY_MINI=0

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
    .venv\Scripts\python.exe -c "import %%~P" 2>nul
    if errorlevel 1 (
        echo   ❌ %%~P - 缺失
        set MISSING=1
        if "%%~P"=="reachy_mini" set NEED_REACHY_MINI=1
    ) else (
        echo   ✅ %%~P
    )
)

echo.
if %MISSING%==1 (
    echo 🔧 发现缺失的依赖包，正在自动安装...
    echo.

    REM 安装 PyPI 依赖
    echo [Step 1/2] 运行 uv sync 安装 PyPI 依赖...
    uv sync
    if errorlevel 1 (
        echo   ❌ uv sync 失败！
        pause
        exit /b 1
    )
    echo   ✅ PyPI 依赖已更新
    echo.

    REM 安装 reachy_mini
    if %NEED_REACHY_MINI%==1 (
        echo [Step 2/2] 安装 reachy_mini SDK (从 GitHub)...
        .venv\Scripts\pip.exe install git+https://github.com/pollen-robotics/reachy_mini.git
        if errorlevel 1 (
            echo   ❌ reachy_mini 安装失败！
            pause
            exit /b 1
        )
        echo   ✅ reachy_mini 已安装
        echo.
    )

    echo 重新检查依赖...
    echo.
    set MISSING=0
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
        .venv\Scripts\python.exe -c "import %%~P" 2>nul
        if errorlevel 1 (
            echo   ❌ %%~P - 仍然缺失！
            set MISSING=1
        ) else (
            echo   ✅ %%~P
        )
    )
    echo.
) else (
    echo ✅ 所有依赖包都已安装！
    echo.
)

echo [3/4] 检查主模块导入...
.venv\Scripts\python.exe -c "import reachy_mini_openclaw.main" 2>nul
if errorlevel 1 (
    echo   ❌ reachy_mini_openclaw.main 导入失败
    set MISSING=1
) else (
    echo   ✅ reachy_mini_openclaw.main 可以导入
)
echo.

echo [4/4] 检查配置文件...
if not exist ".env" (
    echo   ⚠️ .env 文件不存在
    echo   正在从 .env.example 复制...
    copy .env.example .env >nul
    echo   ✅ .env 文件已创建
    echo   ⚠️ 请编辑 .env 文件填入你的 API 密钥！
    echo.
) else (
    echo   ✅ .env 文件存在
)
echo.

echo ========================================
if %MISSING%==0 (
    echo ✅ 所有检查通过！依赖完整。
    echo.
    echo 现在可以启动 ClawBody：
    echo - 双击 start_no_vision.bat (快速启动，无视觉)
    echo - 双击 start_vision.bat (完整启动，带视觉)
) else (
    echo ❌ 仍有问题无法自动修复
    echo.
    echo 可能的原因：
    echo 1. 网络连接问题（无法下载依赖）
    echo 2. Git 未安装（无法安装 reachy_mini）
    echo 3. Python 版本不兼容
    echo.
    echo 请手动检查错误信息并解决。
)
echo ========================================
echo.
pause
