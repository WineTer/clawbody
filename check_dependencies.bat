@echo off
REM ========================================
REM ClawBody 依赖检查与自动修复工具
REM ========================================
REM.

echo 步骤 0: 设置编码...
chcp 65001 >nul 2>&1
if errorlevel 1 (
    echo 警告: 无法设置 UTF-8 编码
    pause
)
echo 编码设置完成
echo.

echo 步骤 1: 切换到脚本目录...
echo 脚本位置: %~dp0
cd /d "%~dp0"
if errorlevel 1 (
    echo 错误: 无法切换到脚本目录！
    echo 当前目录: %CD%
    pause
    exit /b 1
)
echo 成功切换到: %CD%
echo.
pause

echo ========================================
echo ClawBody 依赖检查工具
echo ========================================
echo.

echo 步骤 2: 检查虚拟环境...
if exist ".venv\Scripts\python.exe" (
    echo [OK] 虚拟环境存在
) else (
    echo [ERROR] 虚拟环境不存在！
    echo.
    echo 即将运行: uv sync
    echo 这将安装所有依赖...
    echo.
    pause

    uv sync
    if errorlevel 1 (
        echo.
        echo [ERROR] uv sync 失败！
        echo.
        echo 请确保:
        echo 1. 已安装 uv: pip install uv
        echo 2. 网络连接正常
        echo.
        pause
        exit /b 1
    )
    echo [OK] 虚拟环境已创建
)
echo.
pause

echo 步骤 3: 检查依赖包...
echo.

set MISSING=0
set NEED_REACHY_MINI=0

echo 正在检查: reachy_mini
.venv\Scripts\python.exe -c "import reachy_mini" 2>nul
if errorlevel 1 (
    echo   [MISSING] reachy_mini
    set MISSING=1
    set NEED_REACHY_MINI=1
) else (
    echo   [OK] reachy_mini
)

echo 正在检查: openai
.venv\Scripts\python.exe -c "import openai" 2>nul
if errorlevel 1 (
    echo   [MISSING] openai
    set MISSING=1
) else (
    echo   [OK] openai
)

echo 正在检查: websockets
.venv\Scripts\python.exe -c "import websockets" 2>nul
if errorlevel 1 (
    echo   [MISSING] websockets
    set MISSING=1
) else (
    echo   [OK] websockets
)

echo 正在检查: gradio
.venv\Scripts\python.exe -c "import gradio" 2>nul
if errorlevel 1 (
    echo   [MISSING] gradio
    set MISSING=1
) else (
    echo   [OK] gradio
)

echo 正在检查: ultralytics
.venv\Scripts\python.exe -c "import ultralytics" 2>nul
if errorlevel 1 (
    echo   [MISSING] ultralytics
    set MISSING=1
) else (
    echo   [OK] ultralytics
)

echo 正在检查: supervision
.venv\Scripts\python.exe -c "import supervision" 2>nul
if errorlevel 1 (
    echo   [MISSING] supervision
    set MISSING=1
) else (
    echo   [OK] supervision
)

echo 正在检查: sounddevice
.venv\Scripts\python.exe -c "import sounddevice" 2>nul
if errorlevel 1 (
    echo   [MISSING] sounddevice
    set MISSING=1
) else (
    echo   [OK] sounddevice
)

echo 正在检查: soundfile
.venv\Scripts\python.exe -c "import soundfile" 2>nul
if errorlevel 1 (
    echo   [MISSING] soundfile
    set MISSING=1
) else (
    echo   [OK] soundfile
)

echo 正在检查: opencv-python
.venv\Scripts\python.exe -c "import cv2" 2>nul
if errorlevel 1 (
    echo   [MISSING] opencv-python
    set MISSING=1
) else (
    echo   [OK] opencv-python
)

echo 正在检查: edge-tts
.venv\Scripts\python.exe -c "import edge_tts" 2>nul
if errorlevel 1 (
    echo   [MISSING] edge-tts
    set MISSING=1
) else (
    echo   [OK] edge-tts
)

echo 正在检查: httpx
.venv\Scripts\python.exe -c "import httpx" 2>nul
if errorlevel 1 (
    echo   [MISSING] httpx
    set MISSING=1
) else (
    echo   [OK] httpx
)

echo 正在检查: volcengine
.venv\Scripts\python.exe -c "import volcengine" 2>nul
if errorlevel 1 (
    echo   [MISSING] volcengine
    set MISSING=1
) else (
    echo   [OK] volcengine
)

echo.
if %MISSING%==1 (
    echo 发现缺失的依赖包！
    echo.
    echo 按任意键开始安装...
    pause >nul
    echo.

    echo 步骤 4a: 运行 uv sync...
    uv sync
    if errorlevel 1 (
        echo [ERROR] uv sync 失败！
        pause
        exit /b 1
    )
    echo [OK] uv sync 完成
    echo.

    if %NEED_REACHY_MINI%==1 (
        echo 步骤 4b: 安装 reachy_mini...
        echo 这可能需要几分钟...
        .venv\Scripts\pip.exe install git+https://github.com/pollen-robotics/reachy_mini.git
        if errorlevel 1 (
            echo [ERROR] reachy_mini 安装失败！
            echo.
            echo 请确保:
            echo 1. 已安装 Git: https://git-scm.com/download/win
            echo 2. 可以访问 GitHub
            echo.
            pause
            exit /b 1
        )
        echo [OK] reachy_mini 已安装
        echo.
    )

    echo 重新检查...
    echo.
    set MISSING=0

    .venv\Scripts\python.exe -c "import reachy_mini" 2>nul
    if errorlevel 1 (
        echo   [STILL MISSING] reachy_mini
        set MISSING=1
    ) else (
        echo   [OK] reachy_mini
    )

    .venv\Scripts\python.exe -c "import openai" 2>nul
    if errorlevel 1 set MISSING=1

    .venv\Scripts\python.exe -c "import websockets" 2>nul
    if errorlevel 1 set MISSING=1

    .venv\Scripts\python.exe -c "import gradio" 2>nul
    if errorlevel 1 set MISSING=1

    if %MISSING%==1 (
        echo.
        echo [ERROR] 某些依赖仍然缺失！
        pause
        exit /b 1
    )
    echo.
    echo [OK] 所有依赖已安装
    echo.
) else (
    echo [OK] 所有依赖包都已安装
    echo.
)
pause

echo 步骤 5: 检查主模块...
.venv\Scripts\python.exe -c "import reachy_mini_openclaw.main" 2>nul
if errorlevel 1 (
    echo [ERROR] 无法导入主模块
    set MISSING=1
) else (
    echo [OK] 主模块可以导入
)
echo.
pause

echo 步骤 6: 检查配置文件...
if not exist ".env" (
    echo [WARNING] .env 文件不存在
    echo 正在创建...
    copy .env.example .env >nul 2>&1
    if errorlevel 1 (
        echo [ERROR] 无法创建 .env 文件
        echo 请手动复制 .env.example 为 .env
    ) else (
        echo [OK] .env 文件已创建
        echo 请编辑 .env 填入 API 密钥
    )
) else (
    echo [OK] .env 文件存在
)
echo.
pause

echo ========================================
echo 检查完成！
echo ========================================
echo.
if %MISSING%==0 (
    echo 所有检查通过！
    echo.
    echo 现在可以启动:
    echo - start_no_vision.bat (快速)
    echo - start_vision.bat (完整)
) else (
    echo 存在问题，请查看上方信息
)
echo.
echo 按任意键退出...
pause >nul
