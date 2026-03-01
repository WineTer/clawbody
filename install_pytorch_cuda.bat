@echo off
REM ========================================
REM Install CUDA-enabled PyTorch for Whisper ASR
REM ========================================
chcp 65001 >nul

echo ========================================
echo PyTorch CUDA 版本安装脚本
echo ========================================
echo.
echo 此脚本将安装支持 CUDA 12.4 的 PyTorch 版本
echo 以便 Whisper ASR 可以使用 GPU 加速
echo.

echo 检查当前 PyTorch 安装...
cd /d "%~dp0"
.venv\Scripts\python.exe -c "import torch; print('PyTorch:', torch.__version__); print('CUDA available:', torch.cuda.is_available())" 2>nul

if errorlevel 1 (
    echo PyTorch 未安装
) else (
    echo.
)

echo.
echo 正在卸载现有 PyTorch (如果存在)...
.venv\Scripts\pip.exe uninstall torch torchvision -y >nul 2>&1

echo.
echo 正在安装 PyTorch CUDA 版本...
echo 这可能需要几分钟 (下载约 2.5GB)
echo.

.venv\Scripts\pip.exe install torch torchvision --index-url https://download.pytorch.org/whl/cu124

if errorlevel 1 (
    echo.
    echo ========================================
    echo [ERROR] PyTorch CUDA 版本安装失败！
    echo ========================================
    echo.
    echo 可能的原因:
    echo 1. 网络连接问题
    echo 2. PyTorch 下载服务器不可用
    echo.
    echo 请手动运行:
    echo .venv\Scripts\pip.exe install torch torchvision --index-url https://download.pytorch.org/whl/cu124
    echo.
    pause
    exit /b 1
)

echo.
echo ========================================
echo 验证安装...
echo ========================================
echo.

.venv\Scripts\python.exe -c "import torch; print('PyTorch version:', torch.__version__); print('CUDA available:', torch.cuda.is_available()); print('Device:', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'N/A')"

if errorlevel 1 (
    echo.
    echo [WARNING] 验证失败
) else (
    echo.
    echo ========================================
    echo [OK] PyTorch CUDA 版本安装成功！
    echo ========================================
    echo.
    echo Whisper ASR 现在可以使用 GPU 加速了
    echo.
)

echo 按任意键退出...
pause >nul
