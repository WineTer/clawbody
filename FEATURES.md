# Reachy Pine 功能文档

> 让你的 AI 助手拥有 Reachy Mini 机器人体

## 📋 目录

- [核心功能](#核心功能)
- [语音交互系统](#语音交互系统)
- [Web 控制面板](#web-控制面板)
- [机器人控制工具](#机器人控制工具)
- [人格系统](#人格系统)
- [启动方式](#启动方式)

---

## 核心功能

### 🎯 项目概述

Reachy Pine 是一个将 AI 语音助手与 Reachy Mini 机器人结合的项目，支持：

- **实时语音对话** - 通过语音与机器人自然交流
- **智能对话** - 基于 OpenAI Realtime API 和 OpenClaw
- **联网搜索** - 基于 MCP 协议的实时网络搜索
- **机器人动作** - 头部、身体、天线的各种动作
- **Web 控制面板** - 图形化界面控制机器人

### 🔧 技术架构

```
用户语音 → ASR (火山引擎) → LLM (doubao-seed) → TTS (Edge TTS) → 机器人语音
                                      ↓
                              Tool Calls → 机器人动作
```

---

## 语音交互系统

### ASR (语音识别)

- **提供商**: 火山引擎流式语音识别
- **特点**: 
  - 低延迟实时转写
  - 支持中文语音识别
  - 自动静音检测

### LLM (大语言模型)

- **提供商**: 火山引擎 (豆包)
- **模型**: doubao-seed-2-0-lite-260215
- **特点**:
  - 支持多轮对话
  - 工具调用 (Function Calling)
  - 表情/动作与语音分离输出

### TTS (语音合成)

- **提供商**: Edge TTS (免费)
- **语音**: zh-CN-XiaoxiaoNeural (晓晓)
- **特点**:
  - 自然流畅的中文语音
  - 无需 API 密钥
  - 低延迟

---

## Web 控制面板

### 访问地址

启动命令: `python -m reachy_mini_openclaw.main --web-control`

Web UI 地址: **http://localhost:7861**

### 功能模块

#### 🎭 人格控制

预设人格:
| 人格 | 描述 |
|------|------|
| Clawson (默认) | 友好、乐于助人的 AI 助手，温暖风趣 |
| 调皮版 | 活泼、爱开玩笑、喜欢互动 |
| 专业版 | 专业、简洁、高效 |
| 故事王 | 喜欢讲故事、富有想象力 |
| 禅师 | 平和、深思熟虑、富有哲理 |

- 支持一键切换人格
- 支持自定义人格创建

#### 🎤 语音控制

- **ASR 开关** - 开启/关闭语音识别功能
- **TTS 开关** - 开启/关闭语音合成功能
- **自动回复开关** - 控制机器人是否自动回应

快捷语音命令:
- 👋 打招呼
- 💃 跳个舞
- 👀 看看我
- 😄 讲笑话

#### 🦾 机器人控制

**头部控制:**
- ⬅️ 左 / ➡️ 右
- ⬆️ 上 / ⬇️ 下
- ⬆️ 前 (归位)

**身体控制:**
- ⬅️ 左转 30°
- ➡️ 右转 30°
- ⏺️ 正前 (归位)

**天线控制:**
- 左天线角度: -45° ~ +45°
- 右天线角度: -45° ~ +45°

**表情动作:**
- happy - 开心
- sad - 悲伤
- surprised - 惊讶
- curious - 好奇
- thinking - 思考
- confused - 困惑
- excited - 兴奋

**舞蹈:**
- happy / excited / wave / nod / shake / bounce

#### 💬 对话记录

- 实时查看对话历史
- 支持刷新和清空

#### 📋 系统日志

- 查看系统运行状态
- 调试信息记录

#### ⚙️ 设置

- 显示当前配置信息
- 重置机器人位置
- 停止所有动作

---

## 机器人控制工具

机器人支持以下工具调用:

### look - 头部转向

```json
{"direction": "left|right|up|down|front"}
```

### turn_body - 身体转向

```json
{"direction": "left|right|front"}
```

### antennas - 天线控制

```json
{"left": -45~45, "right": -45~45}
```

### emotion - 表情动作

使用 `pollen-robotics/reachy-mini-emotions-library` 预录制表情库（81个专业表情）:

```json
{"emotion_name": "cheerful1|laughing1|thoughtful1|confused1|surprised1|yes1|no1|sad1|tired1|..."}
```

**表情库状态**: ✅ 已加载 | **可用表情**: 81个

#### 常用表情分类

**积极情绪:**
- `cheerful1` - 欢快（听到好消息）
- `enthusiastic1/2` - 热情/兴奋
- `laughing1/2` - 大笑/轻笑
- `proud1/2/3` - 骄傲/满意/庆祝
- `success1/2` - 成功手势/庆祝

**专注与倾听:**
- `attentive1/2` - 专注倾听
- `understanding1/2` - 点头理解/同意

**好奇与思考:**
- `curious1` - 环顾四周
- `thoughtful1/2` - 向上思考/寻找灵感
- `inquiring1/2/3` - 深入询问/轻微询问/快速提问

**惊讶与困惑:**
- `surprised1/2` - 惊讶/抬头看天
- `amazed1` - 惊讶发现
- `confused1` - 困惑
- `lost1` - 迷茫

**肯定与否定:**
- `yes1` - 点头确认
- `yes_sad1` - 忧伤的"是"
- `no1` - 坚决的"不"
- `no_excited1` - 活泼的"不"

**消极情绪:**
- `sad1/2` - 悲伤/深度悲伤
- `boredom1/2` - 无聊/打瞌睡
- `tired1` - 疲劳打哈欠
- `exhausted1` - 精疲力竭
- `lonely1` - 孤独

**恐惧与焦虑:**
- `fear1` - 恐惧
- `scared1` - 发抖
- `anxiety1` - 焦虑环顾
- `impatient1/2` - 不耐烦

**社交互动:**
- `welcoming1/2` - 欢迎/友好欢迎
- `come1` - 示意靠近
- `go_away1` - 走开
- `loving1` - 友好

**特殊场景:**
- `sleep1` - 入睡（无聊时很有趣）
- `dying1` - 模拟死亡（电量低时搞笑）
- `electric1` - 电流冲击（插电时）
- `reprimand1/2/3` - 训斥（不同程度的生气）

#### 使用方式

**通过 Web 控制面板:**
```
emotion(emotion_name="cheerful1")
```

**AI 自动调用:**
表情已注册为工具，AI 会根据对话内容自动选择合适的表情。

#### 安装舞蹈库（可选）

如需使用专业舞蹈动作：
```bash
.venv\Scripts\pip.exe install reachy-mini-dances-library
```

安装后可用19种舞蹈：simple_nod, head_tilt_roll, side_to_side_sway, dizzy_spin, stumble_and_recover, interwoven_spirals, sharp_side_tilt, side_peekaboo, yeah_nod, uh_huh_tilt, neck_recoil, chin_lead, groovy_sway_and_roll, chicken_peck, side_glance_flick, polyrhythm_combo, grid_snap, pendulum_swing, jackson_square

如果表情库不可用，自动回退到简单头部动作序列。

### dance - 跳舞

使用 `reachy_mini_dances_library` 舞蹈库 (19种舞蹈):

```json
{"dance_name": "happy|excited|wave|nod|shake|bounce"}
```

可用舞蹈: simple_nod, head_tilt_roll, side_to_side_sway, dizzy_spin, stumble_and_recover, interwoven_spirals, sharp_side_tilt, side_peekaboo, yeah_nod, uh_huh_tilt, neck_recoil, chin_lead, groovy_sway_and_roll, chicken_peck, side_glance_flick, polyrhythm_combo, grid_snap, pendulum_swing, jackson_square

### camera - 拍照

```json
{}
```

### face_tracking - 人脸追踪

```json
{"enabled": true|false}
```

### web_search - 联网搜索

基于 MCP (Model Context Protocol) 的实时网络搜索功能:

```json
{"query": "搜索内容", "max_results": 5}
```

**特点:**
- 实时获取最新信息
- 支持新闻、时事、技术文档搜索
- 返回结构化搜索结果（标题、摘要、链接、时间）
- 使用 Zhipu AI Web Search Prime 服务

**配置:**
```env
# .env 配置
MCP_WEB_SEARCH_ENABLED=true
MCP_WEB_SEARCH_URL=https://open.bigmodel.cn/api/mcp/web_search_prime/mcp
MCP_WEB_SEARCH_TOKEN=your-api-token
```

---

## 人格系统

### 系统提示词格式

机器人回复必须遵循以下格式:

```
[表情/动作描述]
要说的内容文本
```

### 修改人格

人格通过 Web 控制面板切换，会实时更新机器人的性格和行为方式。

---

## 启动方式

### 命令行模式 (默认)

```bash
python -m reachy_mini_openclaw.main
```

纯语音交互，无图形界面。

### Web 控制面板模式

```bash
python -m reachy_mini_openclaw.main --web-control
```

启动带 Web UI 的控制面板，可在浏览器中控制机器人。

**可选参数:**
- `--web-port 8080` - 指定端口 (默认 7861)
- `--debug` - 开启调试日志

### Gradio UI 模式

```bash
python -m reachy_mini_openclaw.main --gradio
```

基础 Gradio 界面。

### 其他参数

```bash
--robot-name my-reachy      # 指定机器人名称
--gateway-url ws://x.x.x.x  # OpenClaw 网关地址
--no-camera                 # 禁用摄像头
--no-face-tracking          # 禁用人脸追踪
--profile custom            # 使用自定义人格
```

---

## 环境配置

创建 `.env` 文件配置:

```env
# LLM 提供商
LLM_PROVIDER=volcengine

# 火山引擎 LLM
VOLCENGINE_API_KEY=your-api-key
VOLCENGINE_BASE_URL=https://ark.cn-beijing.volces.com/api/v3
VOLCENGINE_MODEL=doubao-seed-2-0-lite-260215

# 火山引擎 ASR
VOLCENGINE_ASR_APP_ID=your-app-id
VOLCENGINE_ASR_ACCESS_KEY=your-access-key

# OpenClaw 网关
OPENCLAW_GATEWAY_URL=ws://localhost:18789
OPENCLAW_TOKEN=your-token

# 人脸追踪
ENABLE_FACE_TRACKING=false
HEAD_TRACKER_TYPE=yolo

# MCP 联网搜索
MCP_WEB_SEARCH_ENABLED=true
MCP_WEB_SEARCH_URL=https://open.bigmodel.cn/api/mcp/web_search_prime/mcp
MCP_WEB_SEARCH_TOKEN=your-api-token-here
```

---

## 更新日志

### v1.2.0 (最新)

**新增功能:**
- ✨ MCP 联网搜索 (`web_search` 工具)
- 🌐 实时网络信息获取
- 🔍 支持新闻、时事、最新技术搜索
- 📡 完整 MCP 协议实现 (JSON-RPC 2.0 + SSE)

**改进:**
- 🚀 集成 Zhipu AI Web Search Prime
- 📝 结构化搜索结果格式化

### v1.1.0

**新增功能:**
- ✨ Web 控制面板 (`--web-control`)
- 🎭 多人格系统支持 (5种预设 + 自定义)
- 🎤 ASR/TTS 实时开关控制
- 🦾 手动机器人控制面板
- 💬 对话记录查看
- 📋 系统日志监控
- ⚡ 快捷语音命令按钮
- 🔄 机器人位置重置

**改进:**
- 🚀 命令注入系统 (从 Web UI 发送语音命令)
- 🎯 人格实时切换无需重启

### v1.0.0

**核心功能:**
- 🎤 火山引擎流式 ASR 语音识别
- 🧠 火山引擎 doubao-seed 大模型对话
- 🔊 Edge TTS 免费语音合成
- 🦾 Reachy Mini 机器人控制
- 👀 摄像头支持
- 🎭 表情和动作系统

---

## 技术支持

- **GitHub**: https://github.com/WineTer/reachy-pine
- **Reachy Mini SDK**: https://github.com/pollen-robotics/reachy_mini
- **火山引擎**: https://www.volcengine.com/

---

Made with ❤️ for robotics enthusiasts