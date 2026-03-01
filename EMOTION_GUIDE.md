# 表情控制系统使用指南

## 系统状态

✅ **表情库已加载**: `pollen-robotics/reachy-mini-emotions-library`
✅ **可用表情数量**: 81 个专业表情动作
⚠️ **舞蹈库未安装**: 需要安装 `reachy_mini_dances_library`

## 使用方式

### 1. 通过 Web Control Panel

访问 http://localhost:7861，在聊天界面中使用表情工具：

```
emotion(emotion_name="cheerful1")
```

### 2. 通过 OpenAI Realtime API

表情已注册为工具，AI 可以直接调用：

```python
# AI 会自动决定何时使用表情
# 例如：当你说笑话时，AI 可能会调用：
emotion(emotion_name="laughing1")
```

## 常用表情列表

### 积极情绪
| 表情名称 | 描述 | 使用场景 |
|---------|------|---------|
| `cheerful1` | 欢快，像吹口哨 | 听到好消息时 |
| `enthusiastic1` | 热情洋溢 | 听到令人兴奋的消息 |
| `enthusiastic2` | 轻度兴奋 | 一般好消息 |
| `laughing1` | 大笑 | 听到笑话 |
| `laughing2` | 轻笑 | 轻松的笑话 |
| `proud1` | 骄傲地环顾四周 | 完成任务后 |
| `proud2` | 满意 | 成功完成某事 |
| `proud3` | 庆祝成功 | "我做到了！" |
| `success1` | 成功的手势 | 任务完成 |
| `success2` | 庆祝 | 好消息或成就 |
| `grateful1` | 表达感激 | 收到赞美或帮助 |
| `helpful1` | 乐于助人 | 很高兴能帮忙 |
| `helpful2` | 感谢的手势 | 说"谢谢" |

### 专注与倾听
| 表情名称 | 描述 | 使用场景 |
|---------|------|---------|
| `attentive1` | 专注倾听 | 鼓励对方继续说 |
| `attentive2` | 倾听 | 可以与 attentive1 交替 |
| `understanding1` | 点头表示理解 | 表明我懂了 |
| `understanding2` | 点头同意 | "是的" |

### 好奇与思考
| 表情名称 | 描述 | 使用场景 |
|---------|------|---------|
| `curious1` | 环顾四周 | 与多人对话时 |
| `thoughtful1` | 向上寻找灵感 | 复杂情况下的思考 |
| `thoughtful2` | 向上思考 | 想出新主意 |
| `inquiring1` | 想要更深入了解 | 需要更多细节 |
| `inquiring2` | 轻微询问 | 边想边问 |
| `inquiring3` | 快速提问 | 问一个问题 |

### 惊讶与困惑
| 表情名称 | 描述 | 使用场景 |
|---------|------|---------|
| `surprised1` | 惊讶 | 意外的事情 |
| `surprised2`` | 抬头看天 | 突然出现或"boo" |
| `amazed1` | 惊讶发现 | 发现非凡事物 |
| `confused1` | 困惑 | 不知道如何回答 |
| `lost1` | 迷茫 | 不知道该做什么 |
| `incomprehensible2` | 不理解 | 不懂指令或说的内容 |
| `uncertain1` | 不确定 | 没有明确意见 |

### 肯定与否定
| 表情名称 | 描述 | 使用场景 |
|---------|------|---------|
| `yes1` | 长时间点头 | 确认对方的话 |
| `yes_sad1` | 忧伤的"是" | 勉强同意 |
| `no1` | 坚决的"不" | 最终决定 |
| `no_excited1` | 活泼的"不" | 玩笑式拒绝 |
| `no_sad1` | 悲伤的"不" | 不想做但必须做 |

### 消极情绪
| 表情名称 | 描述 | 使用场景 |
|---------|------|---------|
| `sad1` | 非常悲伤 | 开始呜咽 |
| `sad2` | 深度悲伤 | 绝望、失望 |
| `downcast1` | 沮丧 | 长时间的消极动作 |
| `boredom1` | 无聊 | 无人对话2分钟 |
| `boredom2`` | 无聊打瞌睡 | 持续沉默 |
| `tired1` | 疲劳打哈欠 | 任务之间 |
| `exhausted1`` | 精疲力竭 | 工作太久 |
| `lonely1` | 孤独 | 没有互动 |

### 恐惧与焦虑
| 表情名称 | 描述 | 使用场景 |
|---------|------|---------|
| `fear1` | 恐惧 | 威胁或危险情况 |
| `scared1` | 发抖 | 焦虑或担忧 |
| `anxiety1` | 焦虑环顾 | 感到恐惧 |
| `impatient1` | 不耐烦 | 希望事情快一点 |
| `impatient2` | 不耐烦 | 不同意或拖延 |
| `frustrated1` | 挫败 | 做不到某事 |
| `furious1` | 暴怒 | 对所说的话感到愤怒 |

### 其他情绪
| 表情名称 | 描述 | 使用场景 |
|---------|------|---------|
| `shy1` | 害羞 | 面对棘手问题 |
| `disgusted1` | 厌恶 | 被提供食物或饮料 |
| `displeased1` | 不满意 | 不满意某人说的或做的 |
| `displeased2` | 不同意 | 不同意或解决方案不合适 |
| `irritated1` | 恼火 | 某事不合心意 |
| `irritated2` | 震惊并怒吼 | 愤慨 |
| `contempt1` | 轻视 | 觉得对方言行粗鲁 |
| `indifferent1` | 漠不关心 | "哦，好吧" |
| `resigned1` | 顺从 | 悲伤的"是"或暴躁的"OK" |
| `calming1` | 安抚 | 对方看起来有压力 |
| `serenity1`` | 宁静 | 试图平静下来 |
| `relief1`` | 如释重负 | 困难情况解决 |
| `relief2`` | 安慰 | 缓解轻度烦躁 |

### 社交互动
| 表情名称 | 描述 | 使用场景 |
|---------|------|---------|
| `welcoming1` | 欢迎 | 问候某人 |
| `welcoming2` | 友好欢迎 | "欢迎"或"荣幸之至" |
| `come1` | 示意靠近 | 邀请对方靠近 |
| `go_away1` | 走开 | 不想再说话 |
| `loving1` | 友好 | 被称赞或喜欢 |
| `oops1` | 糟糕 | 犯了错误 |
| `oops2`` | 忘记了 | "哎呀，我忘了" |

### 舞蹈动作（表情库内置）
| 表情名称 | 描述 | 使用场景 |
|---------|------|---------|
| `dance1` | 简单舞蹈动作 | 开心或兴奋 |
| `dance2` | 另一个舞蹈 | 听到音乐 |
| `dance3` | 更有活力的舞蹈 | 充满活力的扭动 |

### 特殊场景
| 表情名称 | 描述 | 使用场景 |
|---------|------|---------|
| `dying1` | 模拟死亡 | 电量低时的搞笑死亡 |
| `electric1` | 电流冲击 | 插电时从下到上的电流 |
| `sleep1` | 入睡 | 无聊故事时很有趣 |
| `reprimand1` | 训斥 | 不赞成某人的行为 |
| `reprimand2` | 训斥（长版本） | 开始生气 |
| `reprimand3` | 训斥（搞笑） | 觉得对方在说傻话 |
| `rage1` | 暴怒 | 对不公或极度愤怒 |

## 完整表情列表

要查看所有 81 个表情，运行：

```bash
cd C:\Users\Administrator\clawbody
.venv\Scripts\python.exe -c "
from reachy_mini.motion.recorded_move import RecordedMoves
rm = RecordedMoves('pollen-robotics/reachy-mini-emotions-library')
for e in rm.list_moves():
    print(f'{e}: {rm.get(e).description}')
"
```

## 安装舞蹈库（可选）

如果需要使用专业舞蹈动作，安装：

```bash
cd C:\Users\Administrator\clawbody
.venv\Scripts\pip.exe install reachy-mini-dances-library
```

安装后可用的舞蹈动作：
- `simple_nod`: 简单的上下点头
- `head_tilt_roll`: 左右转头
- `side_to_side_sway`: 左右摇摆
- `dizzy_spin`: 晕头转向的圆周运动
- `stumble_and_recover`: 踉跄和恢复
- `interwoven_spirals`: 复杂的螺旋运动
- 等等...

## 表情控制原理

表情系统使用 `pollen-robotics/reachy-mini-emotions-library`，这是官方的预录表情动作库。

工作流程：
1. AI 决定使用表情 → 调用 `emotion` 工具
2. 工具创建 `EmotionQueueMove` 对象
3. Move 被加入 `MovementManager` 的队列
4. 100Hz 控制循环以 10ms 精度播放表情动作
5. 表情动作与其他运动（说话动画、人脸追踪等）平滑融合

## 技术实现

- **表情加载**: `RecordedMoves("pollen-robotics/reachy-mini-emotions-library")`
- **Move 包装**: `EmotionQueueMove` 实现 `Move` 接口
- **队列系统**: `MovementManager` 管理表情队列
- **平滑融合**: 表情作为主动作，与说话动画、人脸追踪等次级偏移叠加

## 故障排除

### 表情不工作

1. 检查日志中是否显示：
   ```
   [INFO] Emotion library loaded from pollen-robotics/reachy-mini-emotions-library
   ```

2. 验证表情名称是否正确（区分大小写）

3. 检查机器人连接状态

### 表情名称错误

如果使用了不存在的表情，系统会返回：
```
{"status": "error", "message": "Emotion 'xyz1' not found. Available emotions: ..."}
```

使用上述列表中的正确名称。

## 相关文件

- 表情包装类: `src/reachy_mini_openclaw/moves.py` (EmotionQueueMove)
- 工具定义: `src/reachy_mini_openclaw/tools/core_tools.py` (emotion 工具)
- 运动管理: `src/reachy_mini_openclaw/moves.py` (MovementManager)
