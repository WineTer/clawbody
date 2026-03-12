---
title: Reachy Pine
emoji: 🌲
colorFrom: green
colorTo: teal
sdk: static
pinned: false
short_description: 让 AI 助手拥有 Reachy Mini 机器人体
tags:
 - reachy_pine
 - reachy_mini
 - reachy_mini_python_app
 - embodied-ai
 - ai-assistant
 - voice-assistant
 - robotics
 - conversational-ai
 - physical-ai
 - robot-body
 - speech-to-speech
 - multimodal
 - vision
 - expressive-robot
 - simulation
 - mujoco
 - face-tracking
 - face-detection
 - eye-contact
 - human-robot-interaction
 - volcengine
 - kimi
 - streaming-asr
 - silero-vad
---

# 🌲🤖 Reachy Pine

**让你的 AI 助手拥有 Reachy Mini 机器人体！**

Reachy Pine 是一个将 AI 语音助手与 Reachy Mini 机器人结合的项目，支持实时语音对话、智能表情动作、人脸追踪等功能。你的 AI 助手现在可以看、听、说、动了！

![Reachy Mini Dance](https://huggingface.co/spaces/pollen-robotics/reachy_mini_conversation_app/resolve/main/docs/assets/reachy_mini_dance.gif)

[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)

---

## ✨ 核心功能

### 🎤 语音交互系统
- **流式 ASR 语音识别** - 火山引擎流式语音识别，边说边识别，低延迟
- **Silero VAD 语音检测** - 基于深度学习的语音活动检测，准确识别语音段落
- **火山引擎 TTS 语音合成** - 支持情感语音，自然流畅的中文语音
- **多 ASR/TTS 支持** - 可切换到本地 Whisper ASR 或 Edge TTS

### 🧠 智能对话
- **Kimi 大模型** - 使用月之暗面 Kimi 模型进行智能对话
- **工具调用** - 支持表情、动作、拍照等机器人工具调用
- **联网搜索** - 基于 MCP 协议的实时网络搜索

### 👁️ 视觉系统
- **人脸追踪** - 使用 MediaPipe 或 YOLO 进行实时人脸追踪
- **自然眼神交流** - 机器人会看着你说话
- **视觉识别** - 通过摄像头识别环境

### 💃 表情动作
- **81 种表情** - 使用 reachy-mini-emotions-library 专业表情库
- **19 种舞蹈** - 可选安装 reachy-mini-dances-library 舞蹈库
- **音频驱动动作** - 说话时头部自然摆动

### 🖥️ Web 控制面板
- **实时语音控制** - ASR/TTS 实时开关
- **机器人控制** - 头部、身体、天线控制
- **人格切换** - 5 种预设人格 + 自定义人格
- **对话记录** - 实时查看对话历史

---

## 🏗️ 技术架构

```
┌─────────────────────────────────────────────────────────────────┐
│                        用户语音 / 麦克风                          │
└─────────────────────────────┬───────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│              Reachy Mini 机器人 (或模拟器)                        │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────────┐  │
│  │  麦克风      │  │   摄像头    │  │    动作系统             │  │
│  │  (输入)      │  │  (视觉)     │  │ (头部、天线、身体)       │  │
│  └──────┬──────┘  └──────┬──────┘  └────────────▲────────────┘  │
└─────────┼────────────────┼──────────────────────┼───────────────┘
          │                │                      │
          ▼                ▼                      │
┌─────────────────────────────────────────────────┼───────────────┐
│                     Reachy Pine                 │               │
│  ┌─────────────────────────────────────────────┼────────────┐  │
│  │              语音处理管道                    │            │  │
│  │  • Silero VAD (语音检测)                    │            │  │
│  │  • 流式 ASR (火山引擎/Whisper)              │            │  │
│  │  • LLM (Kimi)                              │            │  │
│  │  • TTS (火山引擎带情感/Edge TTS)           ─┘            │  │
│  └─────────────────────────────────────────────────────────┘  │
│                           │                                     │
│                           ▼                                     │
│  ┌─────────────────────────────────────────────────────────┐  │
│  │              工具调用系统                                 │  │
│  │  • 表情动作 (81种表情)                                   │  │
│  │  • 头部/身体控制                                         │  │
│  │  • 拍照/视觉识别                                         │  │
│  └─────────────────────────────────────────────────────────┘  │
│                           │                                     │
│                           ▼                                     │
│  ┌─────────────────────────────────────────────────────────┐  │
│  │              MCP 联网搜索                                 │  │
│  │  • 实时网络搜索                                          │  │
│  │  • 新闻、时事、最新信息                                   │  │
│  └─────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
```

---

## 📋 系统要求

### 方式 A: 使用物理机器人
- [Reachy Mini](https://www.pollen-robotics.com/reachy-mini/) 机器人 (Wireless 或 Lite)

### 方式 B: 使用模拟器（无需硬件！）
- 任何支持 Python 3.11+ 的电脑
- 安装: `pip install "reachy-mini[mujoco]"`
- [模拟器设置指南](https://huggingface.co/docs/reachy_mini/platforms/simulation/get_started)

### 软件要求（两种方式）
- Python 3.11+
- [Reachy Mini SDK](https://github.com/pollen-robotics/reachy_mini)
- 火山引擎 API 密钥（ASR、TTS、LLM）

---

## 🚀 安装

### Windows 用户（推荐）

```batch
# 方式 1: 一键安装（推荐）
# 双击运行: install_all.bat

# 方式 2: 手动安装
git clone https://github.com/WineTer/reachy-pine.git
cd reachy-pine

# 安装依赖
uv sync

# 安装 Reachy Mini SDK
uv pip install git+https://github.com/pollen-robotics/reachy_mini.git

# 复制配置文件
copy .env.example .env
# 编辑 .env 填入你的 API 密钥
notepad .env
```

**可用的启动脚本：**

| 脚本 | 说明 |
|------|------|
| `install_all.bat` | 一键安装所有依赖 |
| `install_pytorch_cuda.bat` | 安装 CUDA PyTorch（Whisper GPU 加速） |
| `check_dependencies.bat` | 验证依赖安装 |
| `start_no_vision.bat` | 启动（无视觉模型，更快） |
| `start_vision.bat` | 启动（带本地视觉模型） |
| `restart_simple.bat` | 重启（杀死 7861 端口进程） |

### Linux/macOS 用户

```bash
# 克隆项目
git clone https://github.com/WineTer/reachy-pine
cd reachy-pine

# 创建虚拟环境
python -m venv .venv
source .venv/bin/activate

# 安装依赖
pip install -e ".[mediapipe_vision]"
pip install "reachy-mini[mujoco]"

# 配置
cp .env.example .env
# 编辑 .env 填入你的 API 密钥

# 启动模拟器
reachy-mini-daemon --sim

# 启动 Reachy Pine
reachy-pine --gradio
```

---

## ⚙️ 配置

创建 `.env` 文件并配置以下内容：

```bash
# ================================
# LLM 配置（必需）
# ================================
LLM_PROVIDER=volcengine

# 火山引擎 LLM (Kimi)
VOLCENGINE_API_KEY=your-api-key
VOLCENGINE_BASE_URL=https://ark.cn-beijing.volces.com/api/coding/v3
VOLCENGINE_MODEL=kimi-k2.5

# ================================
# ASR 语音识别配置（必需）
# ================================
ASR_PROVIDER=volcengine  # volcengine / whisper

# 火山引擎流式 ASR
VOLCENGINE_ASR_APP_ID=your-app-id
VOLCENGINE_ASR_ACCESS_KEY=your-access-key

# 本地 Whisper ASR（可选）
WHISPER_MODEL=base       # tiny / base / small / medium / large
WHISPER_DEVICE=cuda      # cuda / cpu / auto
WHISPER_COMPUTE_TYPE=float16  # float16 / int8

# ================================
# TTS 语音合成配置（必需）
# ================================
TTS_PROVIDER=volcengine  # volcengine / edge

# 火山引擎 TTS（带情感支持）
VOLCENGINE_TTS_APP_ID=your-app-id
VOLCENGINE_TTS_ACCESS_TOKEN=your-access-token
VOLCENGINE_TTS_VOICE_TYPE=zh_female_cancan_mars_bigtts

# ================================
# 视觉配置（可选）
# ================================
ENABLE_FACE_TRACKING=false
HEAD_TRACKER_TYPE=yolo   # yolo / mediapipe

# ================================
# MCP 联网搜索（可选）
# ================================
MCP_WEB_SEARCH_ENABLED=true
MCP_WEB_SEARCH_URL=https://open.bigmodel.cn/api/mcp/web_search_prime/mcp
MCP_WEB_SEARCH_TOKEN=your-api-token
```

---

## 🎮 使用方式

### 启动 Web 控制面板（推荐）

```bash
# Windows
start_vision.bat

# 或命令行
python -m reachy_mini_openclaw.main --web-control
```

访问 **http://localhost:7861** 打开控制面板。

### 命令行选项

| 选项 | 说明 |
|------|------|
| `--web-control` | 启动 Web 控制面板 |
| `--web-port 8080` | 指定端口（默认 7861） |
| `--debug` | 启用调试日志 |
| `--gradio` | 启动 Gradio UI |
| `--no-camera` | 禁用摄像头 |
| `--no-face-tracking` | 禁用人脸追踪 |
| `--head-tracker TYPE` | 人脸追踪器：`yolo` 或 `mediapipe` |

---

## 🛠️ 机器人能力

| 能力 | 说明 |
|------|------|
| **表情动作** | 81 种专业表情（开心、好奇、思考、困惑等） |
| **人脸追踪** | 自动追踪人脸，保持眼神交流 |
| **头部控制** | 上下左右看、归位 |
| **身体控制** | 左右转身 |
| **天线控制** | 双天线角度控制 (-45° ~ +45°) |
| **拍照** | 通过摄像头拍照识别环境 |
| **跳舞** | 19 种舞蹈动画（需安装舞蹈库） |
| **联网搜索** | 实时获取网络信息 |

---

## 📝 ASR/VAD/流式语音说明

### VAD (语音活动检测)

项目使用 **Silero VAD** 进行语音检测：

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `threshold` | 0.6 | 语音概率阈值 |
| `min_silence_ms` | 400ms | 静音结束时间 |
| `min_speech_ms` | 250ms | 最小语音时长 |

特点：
- 基于深度学习，比能量检测更准确
- 自动区分语音和背景噪音
- 回退机制：Silero 加载失败时自动回退到能量检测

### 流式 ASR

火山引擎流式 ASR 支持：
- **边说边识别** - 无需等待说完
- **中间结果** - 实时显示识别中的文本
- **低延迟** - 更快的响应时间

```python
# 流式 ASR 使用示例
session = VolcengineStreamingSession()
await session.start()

# 发送音频
await session.send_audio(audio_chunk)

# 获取结果
async for result in session.results():
    if result.is_final:
        print(f"最终结果: {result.text}")
    else:
        print(f"中间结果: {result.text}")

await session.stop()
```

---

## 🖥️ 模拟器使用

无需物理机器人，使用 MuJoCo 模拟器：

```bash
# 安装模拟器支持
pip install "reachy-mini[mujoco]"

# 启动模拟器（打开 3D 窗口）
reachy-mini-daemon --sim

# 带场景物体
reachy-mini-daemon --sim --scene minimal
```

访问 http://localhost:8000 查看机器人仪表盘。

---

## 📦 可选依赖

### 舞蹈库
```bash
.venv\Scripts\pip.exe install reachy-mini-dances-library
```
安装后可用 19 种舞蹈：simple_nod, head_tilt_roll, side_to_side_sway, dizzy_spin 等

### GPU 加速（Whisper ASR）
```batch
install_pytorch_cuda.bat
```
- ~5-10x 更快的 Whisper 推理
- 支持更大的模型（medium, large）

---

## 📄 许可证

本项目基于 Apache 2.0 许可证 - 详见 [LICENSE](LICENSE) 文件。

---

## 🙏 致谢

Reachy Pine 基于以下项目构建：

- [Pollen Robotics](https://www.pollen-robotics.com/) - Reachy Mini 机器人、SDK 和模拟器
- [火山引擎](https://www.volcengine.com/) - ASR、TTS、LLM 服务
- [月之暗面](https://www.moonshot.cn/) - Kimi 大模型
- [OpenAI](https://openai.com/) - 部分语音 API
- [MuJoCo](https://mujoco.org/) - 物理模拟引擎
- [Silero VAD](https://github.com/snakers4/silero-vad) - 语音活动检测

---

---

Made with ❤️ for robotics enthusiasts
