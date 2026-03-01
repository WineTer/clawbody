# ClawBody 启动参数指南

## 环境设置

### 首次安装

```bash
# 1. 克隆项目（如果还没有）
git clone https://github.com/WineTer/clawbody.git
cd clawbody

# 2. 安装 Python 依赖
uv sync

# 3. 安装 Reachy Mini SDK（重要！）
# Reachy Mini SDK 不在 PyPI 上，需要从 GitHub 安装
.venv\Scripts\pip.exe install git+https://github.com/pollen-robotics/reachy_mini.git

# 4. 复制配置文件
copy .env.example .env

# 5. 编辑 .env 文件，填入你的 API 密钥
notepad .env
```

### 验证安装

运行 `check_dependencies.bat` 确保所有依赖都已安装。

## 快速启动

### 标准启动（带视觉模型）
```bash
# 方式1: 使用批处理文件
start_clawbody.bat

# 方式2: 使用Python命令
.venv\Scripts\python.exe -m reachy_mini_openclaw.main

# 方式3: 在新窗口启动
start "ClawBody" cmd /k "title ClawBody && .venv\Scripts\python.exe -m reachy_mini_openclaw.main"
```

### 快速启动（无视觉模型）
```bash
# 启动更快，节省约1GB内存
start_no_vision.bat
```

---

## 环境变量配置

### 视觉相关

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `ENABLE_LOCAL_VISION` | `false` | 是否启用本地视觉模型 (true/false) |
| `LOCAL_VISION_MODEL` | `HuggingFaceTB/SmolVLM2-500M-Video-Instruct` | 本地视觉模型路径 |
| `VISION_DEVICE` | `cuda` | 视觉模型运行设备 (cuda/cpu) |
| `VISION_BACKEND` | `auto` | 视觉后端 (auto/local/openai/claude/gemini) |

### LLM 提供商

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `LLM_PROVIDER` | `volcengine` | LLM 提供商 (volcengine/openai) |
| `OPENAI_API_KEY` | - | OpenAI API密钥 |
| `OPENAI_MODEL` | `gpt-4o-realtime-preview-2024-12-17` | OpenAI 模型 |
| `OPENAI_VOICE` | `cedar` | OpenAI 语音 |
| `VOLCENGINE_API_KEY` | - | 火山引擎 API密钥 |
| `VOLCENGINE_BASE_URL` | `https://ark.cn-beijing.volces.com/api/coding/v3` | 火山引擎 API地址 |
| `VOLCENGINE_MODEL` | `kimi-k2.5` | 火山引擎模型 |

### 语音识别与合成

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `VOLCENGINE_ASR_APP_ID` | - | 火山引擎 ASR 应用ID |
| `VOLCENGINE_ASR_ACCESS_KEY` | - | 火山引擎 ASR 访问密钥 |
| `VOLCENGINE_ASR_RESOURCE_ID` | `volc.bigasr.sauc.duration` | ASR 资源ID |
| `VOLCENGINE_TTS_APP_ID` | - | 火山引擎 TTS 应用ID |
| `VOLCENGINE_TTS_ACCESS_TOKEN` | - | 火山引擎 TTS 访问令牌 |
| `VOLCENGINE_TTS_VOICE_TYPE` | `zh_female_cancan_mars_bigtts` | TTS 语音类型 |

### OpenClaw 网关

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `OPENCLAW_GATEWAY_URL` | `ws://localhost:18789` | OpenClaw 网关地址 |
| `OPENCLAW_TOKEN` | - | OpenClaw 令牌 |
| `OPENCLAW_AGENT_ID` | `main` | OpenClaw 代理ID |
| `OPENCLAW_SESSION_KEY` | `main` | OpenClaw 会话密钥 |

### 机器人配置

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `ROBOT_NAME` | - | 机器人名称 |
| `ENABLE_OPENCLAW_TOOLS` | `true` | 是否启用 OpenClaw 工具 |
| `ENABLE_CAMERA` | `true` | 是否启用相机 |
| `ENABLE_FACE_TRACKING` | `true` | 是否启用人脸跟踪 |
| `HEAD_TRACKER_TYPE` | `yolo` | 头部跟踪器类型 (yolo/mediapipe) |

---

## 启动模式

### 1. 无视觉模式（最快启动）
```bash
# Windows
set ENABLE_LOCAL_VISION=false
.venv\Scripts\python.exe -m reachy_mini_openclaw.main

# Linux/Mac
ENABLE_LOCAL_VISION=false python -m reachy_mini_openclaw.main
```

### 2. 本地视觉模式（推荐）
```bash
# 使用 SmolVLM2-500M 模型
set ENABLE_LOCAL_VISION=true
set LOCAL_VISION_MODEL=HuggingFaceTB/SmolVLM2-500M-Video-Instruct
set VISION_DEVICE=cuda
.venv\Scripts\python.exe -m reachy_mini_openclaw.main
```

### 3. 在线视觉模式
```bash
# 使用 OpenAI Vision
set VISION_BACKEND=openai
set OPENAI_API_KEY=sk-your-key
.venv\Scripts\python.exe -m reachy_mini_openclaw.main

# 使用 Claude Vision
set VISION_BACKEND=claude
set ANTHROPIC_API_KEY=sk-ant-your-key
.venv\Scripts\python.exe -m reachy_mini_openclaw.main

# 使用 Gemini Vision
set VISION_BACKEND=gemini
set GEMINI_API_KEY=your-key
.venv\Scripts\python.exe -m reachy_mini_openclaw.main
```

### 4. 自动回退模式
```bash
# 依次尝试: 本地 -> OpenAI -> Claude -> Gemini
set ENABLE_LOCAL_VISION=true
set OPENAI_API_KEY=sk-your-key
set ANTHROPIC_API_KEY=sk-ant-your-key
set VISION_BACKEND=auto
.venv\Scripts\python.exe -m reachy_mini_openclaw.main
```

---

## 视觉系统配置

ClawBody 支持多种视觉后端，可根据需求选择本地模型或在线 API。

### 视觉后端对比

| 后端 | 优点 | 缺点 | 费用 |
|------|------|------|------|
| **本地 SmolVLM2** | 免费、快速、隐私保护 | 需要 GPU、理解能力稍弱 | 免费 |
| **OpenAI Vision** | 最佳理解能力、稳定可靠 | 需付费、上传图片 | ~$0.01-0.03/图 |
| **Claude Vision** | 优秀的图像理解 | 需付费、需要网络 | ~$0.02/图 |
| **Gemini Vision** | 快速、免费额度大 | 国内可能需要代理 | 低成本 |
| **自动模式** | 智能回退、高可用 | 配置较复杂 | 取决于后端 |

### 本地 SmolVLM2 配置（推荐）

**模型选项：**
- `SmolVLM2-256M` - 最快，~500MB 显存
- `SmolVLM2-500M` - 平衡，~1GB 显存（推荐）
- `SmolVLM2-1.5B` - 较好质量，~3GB 显存
- `SmolVLM2-2.2B` - 最佳质量，~5GB 显存

**配置示例：**
```env
ENABLE_LOCAL_VISION=true
LOCAL_VISION_MODEL=HuggingFaceTB/SmolVLM2-500M-Video-Instruct
VISION_DEVICE=cuda
VISION_BACKEND=local
```

### 在线 API 配置

**OpenAI Vision:**
```env
OPENAI_API_KEY=sk-your-key
VISION_BACKEND=openai
OPENAI_VISION_MODEL=gpt-4o-mini
```

**Claude Vision:**
```env
ANTHROPIC_API_KEY=sk-ant-your-key
VISION_BACKEND=claude
CLAUDE_VISION_MODEL=claude-3-5-sonnet-20241022
```

**Gemini Vision:**
```env
GEMINI_API_KEY=your-gemini-key
VISION_BACKEND=gemini
GEMINI_VISION_MODEL=gemini-2.0-flash-exp
```

### 使用场景推荐

**场景 1: 离线/隐私优先**
```env
ENABLE_LOCAL_VISION=true
VISION_BACKEND=local
```

**场景 2: 最佳质量**
```env
OPENAI_API_KEY=sk-your-key
VISION_BACKEND=openai
OPENAI_VISION_MODEL=gpt-4o
```

**场景 3: 快速 + 备用**
```env
ENABLE_LOCAL_VISION=true
OPENAI_API_KEY=sk-your-key
VISION_BACKEND=auto
```

### API Key 获取

- **OpenAI**: https://platform.openai.com/api-keys
- **Claude**: https://console.anthropic.com/
- **Gemini**: https://ai.google.dev/

---

## 端口说明

| 端口 | 服务 | 说明 |
|------|------|------|
| 7861 | Web 控制面板 | Gradio Web UI |
| 18789 | OpenClaw 网关 | WebSocket 连接 |

---

## 重启脚本

> **⚠️ 重要**: 所有 .bat 脚本必须在 **cmd.exe** 或 **Windows 资源管理器** 中运行，不能在 Git Bash 中运行！

### 简单重启（推荐）
```batch
# 双击在资源管理器中，或在 cmd.exe 中运行：
restart_simple.bat

# 功能：
# 1. 查找占用端口 7861 的进程并停止
# 2. 等待 3 秒确保进程退出
# 3. 启动新的 ClawBody 实例
```

### 依赖检查
```batch
# 如果手动启动失败，首先运行此脚本检查依赖：
check_dependencies.bat

# 将检查：
# - 虚拟环境是否存在
# - 所有关键依赖包是否安装
# - 主模块能否正常导入
```

### 其他启动脚本
```batch
start_no_vision.bat    # 无视觉模型启动（更快，节省 ~1GB RAM）
start_vision.bat       # 带本地 SmolVLM2 视觉模型启动
```

### Python 版本（跨平台）
```bash
# 如需在 Git Bash 中使用，运行 Python 版本：
python restart_by_port.py
```

---

## 故障排除

### 端口被占用
```bash
# 检查端口占用
netstat -ano | findstr :7861
netstat -ano | findstr :18789

# 使用端口重启脚本自动处理
restart_by_port.bat
```

### 多实例冲突
```bash
# 停止所有 ClawBody 进程
wmic process where "commandline like '%reachy_mini_openclaw%'" get processid
taskkill /F /PID <进程ID>

# 使用重启脚本
python restart_by_port.py
```

### 模型加载失败
```bash
# 检查 CUDA 可用性
python -c "import torch; print(torch.cuda.is_available())"

# 检查内存
nvidia-smi

# 使用无视觉模式启动
start_no_vision.bat
```

---

## 系统要求

### 最低配置（无视觉）
- CPU: 4核心
- RAM: 8GB
- GPU: 不需要

### 推荐配置（本地视觉）
- CPU: 8核心
- RAM: 16GB
- GPU: RTX 4070 SUPER 或更好 (8GB+ VRAM)

### 性能对比

| 启动模式 | 启动时间 | 内存占用 | GPU 占用 |
|----------|----------|----------|----------|
| 无视觉 | ~10秒 | ~2GB | 0MB |
| SmolVLM2-256M | ~30秒 | ~3GB | ~500MB |
| SmolVLM2-500M | ~40秒 | ~4GB | ~1GB |
| SmolVLM2-2.2B | ~90秒 | ~7GB | ~5GB |

---

## 命令行参数

ClawBody 支持以下命令行参数，可以在启动时自定义行为：

### 基础参数

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `--debug` | flag | False | 启用调试日志，输出详细的运行信息 |
| `--robot-name` | string | auto-discover | 指定机器人连接名称（默认自动发现） |
| `--gateway-url` | string | ws://localhost:18789 | OpenClaw 网关地址 |
| `--web-port` | int | 7861 | Web 控制面板端口 |

### 功能开关

| 参数 | 说明 |
|------|------|
| `--no-camera` | 禁用摄像头功能 |
| `--no-openclaw` | 禁用 OpenClaw 集成 |
| `--no-face-tracking` | 禁用人脸跟踪功能 |
| `--local-vision` | 启用本地视觉处理（SmolVLM2） |

### 高级参数

| 参数 | 说明 |
|------|------|
| `--profile` | 使用自定义人格配置文件 |

### 使用示例

```bash
# 基础启动（默认配置）
.venv\Scripts\python.exe -m reachy_mini_openclaw.main

# 调试模式
.venv\Scripts\python.exe -m reachy_mini_openclaw.main --debug

# 指定 Web 端口
.venv\Scripts\python.exe -m reachy_mini_openclaw.main --web-port 8080

# 连接远程 OpenClaw 网关
.venv\Scripts\python.exe -m reachy_mini_openclaw.main --gateway-url ws://192.168.1.100:18789

# 禁用摄像头
.venv\Scripts\python.exe -m reachy_mini_openclaw.main --no-camera

# 禁用人脸跟踪
.venv\Scripts\python.exe -m reachy_mini_openclaw.main --no-face-tracking

# 启用本地视觉
.venv\Scripts\python.exe -m reachy_mini_openclaw.main --local-vision

# 使用自定义人格
.venv\Scripts\python.exe -m reachy_mini_openclaw.main --profile custom

# 组合使用：调试 + 自定义端口 + 禁用人脸跟踪
.venv\Scripts\python.exe -m reachy_mini_openclaw.main --debug --web-port 8080 --no-face-tracking
```

### 完整参数列表

查看帮助信息：
```bash
.venv\Scripts\python.exe -m reachy_mini_openclaw.main --help
```

输出示例：
```
usage: reachy_mini_openclaw.main [-h] [--debug] [--robot-name ROBOT_NAME]
[--gateway-url GATEWAY_URL] [--no-camera] [--no-openclaw]
[--no-face-tracking] [--local-vision] [--profile PROFILE]
[--web-port WEB_PORT]

ClawBody - Give your OpenClaw AI agent a physical robot body

optional arguments:
  -h, --help            show this help message and exit
  --debug              Enable debug logging
  --robot-name ROBOT_NAME
                        Robot name for connection (default: auto-discover)
  --gateway-url GATEWAY_URL
                        OpenClaw gateway URL (from OPENCLAW_GATEWAY_URL env or
                        default: ws://localhost:18789)
  --no-camera          Disable camera functionality
  --no-openclaw         Disable OpenClaw integration
  --no-face-tracking  Disable face tracking
  --local-vision       Enable local vision processing with SmolVLM2
  --profile PROFILE     Custom personality profile to use
  --web-port WEB_PORT   Port for web control panel (default: 7861)
```
