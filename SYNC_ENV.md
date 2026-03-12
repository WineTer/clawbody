# 环境同步指南

## 快速开始

在**新机器**或**新环境**中，使用以下命令快速同步 Reachy Pine 的完整运行环境：

```bash
# 1. 克隆项目（如果还没有）
git clone https://github.com/WineTer/reachy-pine.git
cd reachy-pine

# 2. 安装 uv（如果没有安装）
# Windows (PowerShell)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

# Linux/Mac
curl -LsSf https://astral.sh/uv/install.sh | sh

# 3. 同步环境（自动安装所有依赖）
uv sync

# 4. 配置环境变量
cp .env.example .env
# 编辑 .env 文件，填入必要的 API 密钥

# 5. 启动应用
# 快速启动（无视觉，~15秒）
start_no_vision.bat

# 或完整启动（含视觉，~40秒）
start_vision.bat
```

---

## 详细说明

### uv sync 做什么？

`uv sync` 命令会：
1. ✅ 自动创建虚拟环境（`.venv`）
2. ✅ 安装所有必需的依赖包（164 个包）
3. ✅ 锁定版本号（确保所有人使用相同版本）
4. ✅ 支持可选依赖组

### 可选依赖组

Reachy Pine 支持以下可选功能组：

```bash
# 安装基础依赖 + YOLO 人脸跟踪（推荐）
uv sync --extra yolo_vision

# 安装基础依赖 + MediaPipe 人脸跟踪（更轻量）
uv sync --extra mediapipe_vision

# 安装所有视觉功能
uv sync --extra all_vision

# 安装本地视觉模型支持（SmolVLM2）
uv sync --extra local_vision

# 安装开发工具
uv sync --extra dev

# 安装所有可选依赖
uv sync --all-extras
```

### 依赖清单

**核心依赖**（自动安装）：
- `openai` - OpenAI API 客户端
- `fastrtc` - 实时音频流处理
- `numpy`, `scipy` - 科学计算
- `sounddevice`, `soundfile` - 音频播放/录制
- `opencv-python` - 计算机视觉
- `websockets` - WebSocket 客户端（OpenClaw 网关）
- `httpx` - HTTP 客户端（MCP 联网搜索）
- `gradio` - Web 控制面板 UI
- `python-dotenv` - 环境变量管理
- `edge-tts` - 免费语音合成
- `pydub` - 音频格式转换

**YOLO 视觉**（`--extra yolo_vision`）：
- `ultralytics` - YOLO 目标检测
- `supervision` - 视觉工具集

**MediaPipe 视觉**（`--extra mediapipe_vision`）：
- `mediapipe` - Google MediaPipe

**本地视觉模型**（`--extra local_vision`）：
- `torch` - PyTorch 深度学习框架
- `transformers` - HuggingFace 模型库
- `huggingface-hub` - 模型下载工具
- `accelerate` - 模型加速

**开发工具**（`--extra dev`）：
- `pytest` - 测试框架
- `ruff` - 代码检查和格式化
- `mypy` - 静态类型检查

---

## 系统要求

### 最低配置（无视觉模式）
- **Python**: 3.11 或更高
- **操作系统**: Windows 10+, macOS 12+, 或 Linux
- **内存**: 8GB RAM
- **磁盘**: 2GB 可用空间
- **GPU**: 不需要

### 推荐配置（含视觉模式）
- **Python**: 3.11 或更高
- **操作系统**: Windows 10+, macOS 12+, 或 Linux
- **内存**: 16GB RAM
- **磁盘**: 10GB 可用空间（用于视觉模型）
- **GPU**: NVIDIA RTX 4070 SUPER 或更好（8GB+ VRAM）
  - CUDA 11.8+ 或 12.x

---

## 常见问题

### Q: uv sync 失败怎么办？

**A**: 检查以下几点：

1. **Python 版本**：确保 Python 3.11+
   ```bash
   python --version
   ```

2. **网络连接**：确保能访问 PyPI
   ```bash
   # 如果在国内，可能需要配置镜像源
   uv sync --index-url https://pypi.tuna.tsinghua.edu.cn/simple
   ```

3. **编译工具**：某些包需要编译器
   - **Windows**: 安装 Visual Studio Build Tools
   - **Linux**: `sudo apt install build-essential python3-dev`
   - **macOS**: `xcode-select --install`

### Q: 可以用 pip 代替 uv 吗？

**A**: 可以，但不推荐。Reachy Pine 的依赖管理已迁移到 uv：

```bash
# 如果必须用 pip
pip install -e .
pip install -e ".[yolo_vision,local_vision]"  # 安装可选依赖
```

**缺点**：
- ❌ 不保证版本一致性
- ❌ 安装速度慢 10-100 倍
- ❌ 无法自动处理依赖冲突

### Q: uv sync 会修改我的代码吗？

**A**: 不会。`uv sync` 只会：
- 创建/更新 `.venv` 虚拟环境
- 创建/更新 `uv.lock` 锁文件

不会修改任何源代码。

### Q: 如何更新依赖？

```bash
# 更新到最新兼容版本
uv lock --upgrade

# 更新特定包
uv lock --upgrade-package package-name

# 同步更新后的依赖
uv sync
```

### Q: 如何清理环境？

```bash
# 删除虚拟环境
uv venv --clear

# 或手动删除
rm -rf .venv  # Linux/Mac
rmdir /s .venv  # Windows
```

---

## 版本锁定

Reachy Pine 使用 `uv.lock` 文件锁定所有依赖的精确版本：

- ✅ **开发环境**：确保团队成员使用相同版本
- ✅ **生产环境**：确保部署环境与开发环境一致
- ✅ **问题复现**：确保问题可追溯

**当前锁定的依赖**：164 个包

查看锁文件详情：
```bash
uv lock --verbose
```

---

## 推荐工作流

### 开发新功能时

```bash
# 1. 安装开发依赖
uv sync --extra dev --all-extras

# 2. 激活虚拟环境
# Windows
.venv\Scripts\activate

# Linux/Mac
source .venv/bin/activate

# 3. 运行代码检查
ruff check src/
mypy src/

# 4. 运行测试
pytest

# 5. 添加新依赖后更新锁文件
uv add package-name
# 或
uv lock --upgrade
```

### 部署到生产时

```bash
# 1. 克隆代码
git clone <repo-url>
cd reachy-pine

# 2. 同步环境（精确版本）
uv sync --frozen --no-dev

# 3. 配置环境变量
cp .env.example .env
vim .env  # 填入生产环境配置

# 4. 启动应用
.venv/bin/python -m reachy_mini_openclaw.main
```

---

## 相关文档

- [启动参数指南](STARTUP_GUIDE.md) - 详细的启动选项
- [功能文档](FEATURES.md) - 完整功能列表
- [视觉模型配置](VISION_MODELS.md) - 视觉系统配置

---

**提示**: 首次运行 `uv sync` 可能需要 1-3 分钟下载依赖，之后使用缓存会快很多。
