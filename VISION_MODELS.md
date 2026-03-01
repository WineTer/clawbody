# 视觉模型配置指南

ClawBody 支持多种视觉模型，包括本地模型和在线 API。

## 支持的视觉后端

### 1. 本地 SmolVLM2（默认推荐）

**优点：**
- ✅ 完全免费
- ✅ 快速响应（本地运行）
- ✅ 隐私保护（不上传图片）
- ✅ 无需网络

**缺点：**
- ⚠️ 需要GPU（推荐 RTX 4070 SUPER 或更好）
- ⚠️ 理解能力略逊于大型云端模型

**模型选项：**
- `SmolVLM2-256M` - 最快，~500MB 内存
- `SmolVLM2-500M` - 平衡，~1GB 内存（推荐）
- `SmolVLM2-1.5B` - 较好质量，~3GB 内存
- `SmolVLM2-2.2B` - 最佳质量，~5GB 内存

**配置：**
```env
ENABLE_LOCAL_VISION=true
LOCAL_VISION_MODEL=HuggingFaceTB/SmolVLM2-500M-Video-Instruct
VISION_DEVICE=cuda
VISION_BACKEND=local
```

---

### 2. OpenAI Vision API

**优点：**
- ✅ 最佳理解能力
- ✅ GPT-4o 和 GPT-4o-mini 可选
- ✅ 稳定可靠

**缺点：**
- 💰 需要付费（$0.01-0.03/图）
- 🌐 需要网络连接
- ⚠️ 图片会上传到 OpenAI

**定价：**
- GPT-4o-mini: ~$0.01/图
- GPT-4o: ~$0.03/图

**配置：**
```env
OPENAI_API_KEY=sk-your-openai-key
VISION_BACKEND=openai
OPENAI_VISION_MODEL=gpt-4o-mini
```

---

### 3. Claude Vision API (Anthropic)

**优点：**
- ✅ 优秀的图像理解
- ✅ Claude 3.5 Sonnet 表现出色
- ✅ 支持长文本描述

**缺点：**
- 💰 需要付费（~$0.02/图）
- 🌐 需要网络连接

**配置：**
```env
ANTHROPIC_API_KEY=sk-ant-your-key
VISION_BACKEND=claude
CLAUDE_VISION_MODEL=claude-3-5-sonnet-20241022
```

---

### 4. Google Gemini Vision API

**优点：**
- ✅ Gemini 2.0 Flash 非常快
- ✅ 免费额度较大
- ✅ 价格便宜

**缺点：**
- 🌐 需要网络连接
- ⚠️ 中国大陆可能需要代理

**配置：**
```env
GEMINI_API_KEY=your-gemini-key
VISION_BACKEND=gemini
GEMINI_VISION_MODEL=gemini-2.0-flash-exp
```

---

### 5. 自动模式（推荐）

**自动模式会按顺序尝试所有可用的视觉后端：**

1. 本地 SmolVLM2（最快）
2. OpenAI Vision（如果配置了 API key）
3. Claude Vision（如果配置了 API key）
4. Gemini Vision（如果配置了 API key）
5. OpenClaw 网关（最后的回退选项）

**配置：**
```env
# 启用本地视觉
ENABLE_LOCAL_VISION=true

# 可选：添加在线 API 作为备用
OPENAI_API_KEY=sk-your-key
ANTHROPIC_API_KEY=sk-ant-your-key

# 使用自动模式
VISION_BACKEND=auto
```

---

## 使用场景推荐

### 场景 1：离线/隐私优先
```env
ENABLE_LOCAL_VISION=true
LOCAL_VISION_MODEL=HuggingFaceTB/SmolVLM2-500M-Video-Instruct
VISION_BACKEND=local
```

### 场景 2：最佳质量（不在乎费用）
```env
OPENAI_API_KEY=sk-your-key
VISION_BACKEND=openai
OPENAI_VISION_MODEL=gpt-4o
```

### 场景 3：快速响应 + 备用质量
```env
ENABLE_LOCAL_VISION=true
OPENAI_API_KEY=sk-your-key
VISION_BACKEND=auto
```

### 场景 4：低成本
```env
GEMINI_API_KEY=your-key
VISION_BACKEND=gemini
GEMINI_VISION_MODEL=gemini-2.0-flash-exp
```

---

## API Key 获取

### OpenAI API Key
1. 访问 https://platform.openai.com/api-keys
2. 创建新的 API key
3. 复制到 `.env` 文件

### Anthropic (Claude) API Key
1. 访问 https://console.anthropic.com/
2. 创建 API key
3. 复制到 `.env` 文件

### Google Gemini API Key
1. 访问 https://ai.google.dev/
2. 创建项目并获取 API key
3. 复制到 `.env` 文件

---

## 测试视觉功能

启动应用后，对机器人说：

- "拍张照片看看周围"
- "描述你看到的"
- "我前面有什么？"
- "拍个照"

机器人会自动使用配置的视觉后端来分析图像。

---

## 切换视觉后端

运行时切换后端：

1. 编辑 `.env` 文件
2. 修改 `VISION_BACKEND` 设置
3. 重启应用

```bash
# 停止当前应用
# 编辑 .env
# 重新启动
.venv/Scripts/python.exe -m reachy_mini_openclaw.main
```
