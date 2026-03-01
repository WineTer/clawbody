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

REM 尝试方法1: 使用浅克隆（更快更稳定）
echo 尝试方法1: 浅克隆安装...
.venv\Scripts\pip.exe install git+https://github.com/pollen-robotics/reachy_mini.git@main --config-settings global.depth=1
if not errorlevel 1 (
    echo.
    echo [OK] reachy_mini 已安装
    goto :continue
)

echo.
echo 方法1失败，尝试方法2: 标准克隆...
.venv\Scripts\pip.exe install git+https://github.com/pollen-robotics/reachy_mini.git
if not errorlevel 1 (
    echo.
    echo [OK] reachy_mini 已安装
    goto :continue
)

echo.
echo [ERROR] reachy_mini 安装失败！
echo.
echo 可能的原因:
echo 1. GitHub 临时不可用 (HTTP 502) - 请稍后重试
echo 2. 网络连接问题
echo 3. Git 未安装或不在 PATH 中
echo.
echo 解决方法:
echo 1. 稍后双击此脚本重试
echo 2. 或手动安装: .venv\Scripts\pip.exe install git+https://github.com/pollen-robotics/reachy_mini.git
echo.
pause
exit /b 1

:continue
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
