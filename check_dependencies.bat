@echo off
chcp 65001 >nul
echo ========================================
echo ClawBody 依赖检查与自动修复工具
echo ========================================
echo.

REM 切换到脚本所在目录
cd /d "%~dp0"
echo 当前目录: %CD%
echo.

echo [1/4] 检查虚拟环境...
if not exist ".venv\Scripts\python.exe" (
    echo   ❌ 虚拟环境不存在！
    echo   正在创建虚拟环境并安装依赖...
    echo.
    echo 运行: uv sync
    uv sync
    if errorlevel 1 (
        echo.
        echo   ❌ uv sync 失败！
        echo.
        echo 可能原因：
        echo 1. uv 未安装 - 请运行: pip install uv
        echo 2. 网络连接问题
        echo 3. 权限不足
        echo.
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
    echo 按任意键继续安装...
    pause >nul
    echo.

    REM 安装 PyPI 依赖
    echo [Step 1/2] 运行 uv sync 安装 PyPI 依赖...
    uv sync
    if errorlevel 1 (
        echo   ❌ uv sync 失败！
        echo.
        pause
        exit /b 1
    )
    echo   ✅ PyPI 依赖已更新
    echo.

    REM 安装 reachy_mini
    if %NEED_REACHY_MINI%==1 (
        echo [Step 2/2] 安装 reachy_mini SDK (从 GitHub)...
        echo 这可能需要几分钟时间...
        .venv\Scripts\pip.exe install git+https://github.com/pollen-robotics/reachy_mini.git
        if errorlevel 1 (
            echo.
            echo   ❌ reachy_mini 安装失败！
            echo.
            echo 可能原因：
            echo 1. Git 未安装 - 请安装 Git: https://git-scm.com/download/win
            echo 2. 网络连接问题
            echo 3. GitHub 无法访问
            echo.
            echo 手动安装方法：
            echo .venv\Scripts\pip.exe install git+https://github.com/pollen-robotics/reachy_mini.git
            echo.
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
    echo.
    echo 可能原因：
    echo 1. 某些依赖仍未正确安装
    echo 2. Python 路径问题
    echo.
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
    if errorlevel 1 (
        echo   ❌ .env.example 文件不存在！
        echo   请手动创建 .env 文件
    ) else (
        echo   ✅ .env 文件已创建
        echo   ⚠️ 请编辑 .env 文件填入你的 API 密钥！
    )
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
    echo.
    echo 方式1: 双击 start_no_vision.bat
    echo   - 快速启动（约5秒）
    echo   - 无视觉模型（节省约1GB RAM）
    echo.
    echo 方式2: 双击 start_vision.bat
    echo   - 完整启动（约40秒）
    echo   - 带本地 SmolVLM2 视觉模型
    echo.
) else (
    echo ❌ 仍有问题无法自动修复
    echo.
    echo 可能的原因：
    echo 1. 网络连接问题（无法下载依赖）
    echo 2. Git 未安装（无法安装 reachy_mini）
    echo 3. Python 版本不兼容
    echo 4. 权限不足
    echo.
    echo 请查看上方错误信息并手动解决。
)
echo ========================================
echo.
echo 按任意键退出...
pause >nul
