# ClawBody 情感语音系统集成方案

> 将 decoration-ai 的火山引擎 TTS 和情感系统集成到 ClawBody 机器人

**创建时间**: 2025-03-01
**预计完成时间**: 分三阶段实施

---

## 📋 目录

- [集成目标](#集成目标)
- [技术架构](#技术架构)
- [第一阶段：火山引擎流式TTS](#第一阶段火山引擎流式tts)
- [第二阶段：情感识别+情感TTS](#第二阶段情感识别情感tts)
- [第三阶段：对话情感管理器](#第三阶段对话情感管理器)
- [测试计划](#测试计划)
- [风险与应对](#风险与应对)

---

## 🎯 集成目标

### 当前问题
- ❌ 使用 Edge TTS，音质一般
- ❌ 机器人说话无情感变化
- ❌ 无法根据内容调整语气

### 集成后效果
- ✅ 使用火山引擎流式 TTS，音质更好
- ✅ 9种情感自动识别（开心/悲伤/好奇等）
- ✅ 情感驱动的语音参数（语速/音调/音量）
- ✅ 对话情感共情机制
- ✅ 与机器人表情动作联动

---

## 🏗️ 技术架构

### 新增模块结构

```
src/reachy_mini_openclaw/
├── emotion/                    # 新增：情感系统
│   ├── __init__.py
│   ├── emotions.py             # 情感枚举和参数定义
│   ├── recognizer.py           # 情感识别器
│   └── manager.py              # 对话情感管理器
├── tts/                        # 新增：TTS系统
│   ├── __init__.py
│   ├── volcengine_tts.py       # 火山引擎TTS客户端
│   └── emotion_tts.py          # 情感TTS包装器
├── config.py                   # 修改：添加TTS配置
├── voice_handler.py            # 修改：集成情感TTS
└── tools/core_tools.py         # 修改：情感与动作联动
```

### 数据流

```
用户语音
    ↓
ASR识别 (火山引擎) ← 已有
    ↓
LLM生成回复 (火山引擎) ← 已有
    ↓
情感识别 ← 新增
    ↓
情感参数映射 ← 新增
    ↓
TTS合成 (火山引擎) ← 替换Edge TTS
    ↓
机器人播放 + 表情动作 ← 已有
```

---

## 🚀 第一阶段：火山引擎流式TTS

**目标**: 替换 Edge TTS，使用火山引擎流式 TTS

**预估时间**: 1小时
**难度**: ⭐⭐☆☆☆

### 1.1 配置更新

**文件**: `.env`
```bash
# 新增火山引擎 TTS 配置
VOLCENGINE_TTS_APP_ID=8352276659
VOLCENGINE_TTS_ACCESS_TOKEN=fdgRq_RnB4TI0KZwVJ2K1zn9tEx96A11
VOLCENGINE_TTS_VOICE_TYPE=zh_female_cancan_mars_bigtts  # 清晰女声
VOLCENGINE_TTS_API_URL=wss://openspeech.bytedance.com/api/v1/tts/ws_binary
```

**文件**: `config.py`
```python
@dataclass
class Config:
    # ... 现有配置 ...

    # Volcengine TTS Configuration
    VOLCENGINE_TTS_APP_ID: str = field(default_factory=lambda: os.getenv("VOLCENGINE_TTS_APP_ID", ""))
    VOLCENGINE_TTS_ACCESS_TOKEN: str = field(default_factory=lambda: os.getenv("VOLCENGINE_TTS_ACCESS_TOKEN", ""))
    VOLCENGINE_TTS_VOICE_TYPE: str = field(default_factory=lambda: os.getenv("VOLCENGINE_TTS_VOICE_TYPE", "zh_female_cancan_mars_bigtts"))
    VOLCENGINE_TTS_API_URL: str = field(default_factory=lambda: os.getenv("VOLCENGINE_TTS_API_URL", "wss://openspeech.bytedance.com/api/v1/tts/ws_binary"))
```

### 1.2 创建火山引擎 TTS 客户端

**新文件**: `src/reachy_mini_openclaw/tts/__init__.py`
```python
"""TTS system for ClawBody."""

from .volcengine_tts import VolcengineTTS
from .emotion_tts import EmotionTTSService

__all__ = ['VolcengineTTS', 'EmotionTTSService']
```

**新文件**: `src/reachy_mini_openclaw/tts/volcengine_tts.py`
- 实现火山引擎 WebSocket TTS 客户端
- 支持流式音频输出
- 支持参数调整（speed, volume, pitch）

### 1.3 集成到 VoiceHandler

**修改文件**: `voice_handler.py`
- 移除 Edge TTS 依赖
- 集成 VolcengineTTS
- 保持现有接口不变

---

## 🎭 第二阶段：情感识别 + 情感TTS

**目标**: 让机器人说话带有情感

**预估时间**: 2小时
**难度**: ⭐⭐⭐☆☆

### 2.1 情感系统定义

**新文件**: `src/reachy_mini_openclaw/emotion/__init__.py`
```python
"""Emotion system for ClawBody."""

from .emotions import Emotion, EmotionParams, EMOTION_PRESETS
from .recognizer import EmotionRecognizer

__all__ = ['Emotion', 'EmotionParams', 'EMOTION_PRESETS', 'EmotionRecognizer']
```

**新文件**: `src/reachy_mini_openclaw/emotion/emotions.py`
- 定义 9 种情感枚举
- 定义每种情感的语音参数（speed, volume, pitch）
- 情感预设字典

### 2.2 情感识别器

**新文件**: `src/reachy_mini_openclaw/emotion/recognizer.py`
- 基于关键词的情感识别
- 基于标点符号的情感判断
- 返回 (情感类型, 置信度)

### 2.3 情感TTS服务

**新文件**: `src/reachy_mini_openclaw/tts/emotion_tts.py`
- 集成情感识别器
- 根据情感自动调整TTS参数
- 提供 `synthesize_with_emotion()` 方法

### 2.4 更新VoiceHandler

**修改文件**: `voice_handler.py`
- LLM 回复后自动识别情感
- 调用情感TTS合成
- 传递情感信息到机器人动作系统

---

## 💬 第三阶段：对话情感管理器

**目标**: 实现共情机制

**预估时间**: 1.5小时
**难度**: ⭐⭐⭐☆☆

### 3.1 情感管理器

**新文件**: `src/reachy_mini_openclaw/emotion/manager.py`
- 维护对话情感历史
- 实现共情映射（用户情感 → AI情感）
- 情感状态平滑过渡

### 3.2 集成到对话流程

**修改文件**: `voice_handler.py`
- 处理用户输入时更新情感
- 根据情感状态调整系统提示词
- TTS 时应用当前情感

### 3.3 表情动作联动

**修改文件**: `tools/core_tools.py`
- 情感与机器人表情库映射
- 情感与舞蹈动作联动
- 创建 `express_emotion()` 工具

---

## 📊 测试计划

### 单元测试
- [ ] 情感识别器准确率测试
- [ ] TTS 参数转换测试
- [ ] 情感管理器状态测试

### 集成测试
- [ ] 完整对话流程测试
- [ ] 情感切换测试
- [ ] 错误处理测试

### 用户体验测试
- [ ] 语音质量对比测试
- [ ] 情感表达自然度测试
- [ ] 共情效果测试

---

## ⚠️ 风险与应对

| 风险 | 影响 | 应对措施 |
|------|------|----------|
| TTS API 限流 | 语音合成失败 | 添加重试机制，降级到Edge TTS |
| 情感识别不准确 | 语气不匹配 | 提供手动情感覆盖选项 |
| WebSocket 连接不稳定 | 音频中断 | 实现自动重连 |
| 增加延迟 | 用户体验下降 | 优化流式处理，预加载模型 |

---

## 📝 实施检查清单

### 第一阶段检查清单
- [ ] 创建 `tts/` 目录
- [ ] 实现 `VolcengineTTS` 客户端
- [ ] 更新 `.env` 配置
- [ ] 更新 `config.py`
- [ ] 修改 `voice_handler.py` 集成
- [ ] 测试基础TTS功能
- [ ] 对比音质

### 第二阶段检查清单
- [ ] 创建 `emotion/` 目录
- [ ] 定义情感枚举和参数
- [ ] 实现情感识别器
- [ ] 实现 `EmotionTTSService`
- [ ] 更新 `voice_handler.py`
- [ ] 测试各种情感
- [ ] 调优参数

### 第三阶段检查清单
- [ ] 实现 `ConversationEmotionManager`
- [ ] 集成到对话流程
- [ ] 添加表情动作联动
- [ ] 实现共情映射
- [ ] 完整对话测试
- [ ] 性能优化

---

## 📚 参考资料

- decoration-ai TTS 服务: `decoration-ai/app/services/tts_service.py`
- decoration-ai ASR 服务: `decoration-ai/app/services/asr_service.py`
- 火山引擎 TTS 文档: https://www.volcengine.com/docs/6561/79843
- ClawBody 当前实现: `src/reachy_mini_openclaw/voice_handler.py`

---

**下一步**: 开始执行第一阶段 - 创建火山引擎 TTS 客户端
