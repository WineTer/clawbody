@echo off
chcp 65001 >nul
echo ========================================
echo ClawBody 一键安装脚本
echo ========================================
echo.

cd /d "%~dp0"

echo [1/3] 安装 PyPI 依赖 (uv sync)...
echo.
uv sync
if errorlevel 1 (
    echo.
    echo [ERROR] uv sync 失败！
    pause
    exit /b 1
)
echo.
echo [OK] PyPI 依赖已安装
echo.

echo [2/3] 安装 reachy_mini SDK (从 GitHub)...
echo 这可能需要几分钟，请耐心等待...
echo.
.venv\Scripts\pip.exe install git+https://github.com/pollen-robotics/reachy_mini.git
if errorlevel 1 (
    echo.
    echo [ERROR] reachy_mini 安装失败！
    echo.
    echo 请确保:
    echo 1. 已安装 Git: https://git-scm.com/download/win
    echo 2. 网络连接正常
    echo 3. 可以访问 GitHub
    echo.
    pause
    exit /b 1
)
echo.
echo [OK] reachy_mini 已安装
echo.

echo [3/3] 创建配置文件...
if not exist ".env" (
    copy .env.example .env >nul
    echo [OK] .env 文件已创建
    echo [WARNING] 请编辑 .env 填入你的 API 密钥！
) else (
    echo [OK] .env 文件已存在
)
echo.

echo ========================================
echo 安装完成！
echo ========================================
echo.
echo 现在可以启动 ClawBody：
echo.
echo - 双击 start_no_vision.bat (快速启动，无视觉)
echo - 双击 start_vision.bat (完整启动，带视觉)
echo.
echo 按任意键退出...
pause >nul
