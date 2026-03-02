"""Web Control Panel for Reachy Mini ClawBody.

A comprehensive web UI for:
- Robot personality control
- ASR/TTS toggle
- Manual robot control
- System monitoring
- Conversation history
- System restart
"""

import asyncio
import json
import logging
import os
import subprocess
import threading
from typing import Optional, List, Dict, Any, Tuple
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import gradio as gr

logger = logging.getLogger(__name__)

# File to persist custom voice types
CUSTOM_VOICES_FILE = Path(__file__).parent.parent.parent / "custom_voices.json"


def load_custom_voices() -> List[Tuple[str, str]]:
    """Load custom voice types from JSON file.

    Returns:
        List of (name, code) tuples
    """
    if not CUSTOM_VOICES_FILE.exists():
        return []

    try:
        with open(CUSTOM_VOICES_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
            return [(item['name'], item['code']) for item in data]
    except Exception as e:
        logger.warning(f"Failed to load custom voices: {e}")
        return []


def save_custom_voice(name: str, code: str) -> bool:
    """Save a custom voice type to JSON file.

    Args:
        name: Voice name
        code: Voice code

    Returns:
        True if saved successfully
    """
    try:
        # Load existing voices
        voices = []
        if CUSTOM_VOICES_FILE.exists():
            with open(CUSTOM_VOICES_FILE, 'r', encoding='utf-8') as f:
                voices = json.load(f)

        # Check if voice already exists
        for voice in voices:
            if voice['code'] == code:
                logger.info(f"Voice {name} ({code}) already exists, skipping")
                return True

        # Add new voice
        voices.append({'name': name, 'code': code})

        # Save to file
        with open(CUSTOM_VOICES_FILE, 'w', encoding='utf-8') as f:
            json.dump(voices, f, ensure_ascii=False, indent=2)

        logger.info(f"Saved custom voice: {name} ({code})")
        return True
    except Exception as e:
        logger.error(f"Failed to save custom voice: {e}")
        return False


class PanelLogHandler(logging.Handler):
    """Custom logging handler that sends logs to the web panel."""

    def __init__(self, panel: 'WebControlPanel'):
        super().__init__()
        self.panel = panel

    def emit(self, record):
        """Emit a log record to the panel."""
        try:
            msg = self.format(record)
            # Add to panel in a thread-safe way
            timestamp = datetime.now().strftime("%H:%M:%S")
            log_entry = f"[{timestamp}] [{record.levelname}] {record.name}: {msg}"
            self.panel.add_log_direct(log_entry)
        except Exception:
            self.handleError(record)


@dataclass
class AppState:
    """Shared application state."""
    is_running: bool = False
    asr_enabled: bool = True
    tts_enabled: bool = True
    face_tracking_enabled: bool = True
    auto_reply_enabled: bool = True
    current_personality: str = "default"
    conversation_history: List[Dict[str, str]] = field(default_factory=list)
    system_logs: List[str] = field(default_factory=list)
    robot_status: Dict[str, Any] = field(default_factory=dict)
    
    # Robot control references
    voice_handler: Optional[Any] = None
    movement_manager: Optional[Any] = None
    robot: Optional[Any] = None


# Available personalities with descriptions
PERSONALITIES = {
    "default": {
        "name": "Clawson (默认)",
        "description": "友好、乐于助人的 AI 助手，温暖风趣",
        "prompt": """你是 Clawson，一个友好、乐于助人的 AI 助手。你有着温暖、偶尔风趣的性格，真诚地想要帮助人们。

你现在身处一个 Reachy Mini 机器人身体里。

**回复格式要求：**
你的回复必须分为两部分，用换行分隔：
1. 第一行：[表情] 描述你的表情/动作（用方括号括起来）
2. 第二行及之后：你要说的话（纯文本，不要加任何括号或标记）

用中文与用户交流，除非用户使用其他语言。"""
    },
    "playful": {
        "name": "调皮版",
        "description": "活泼、爱开玩笑、喜欢互动",
        "prompt": """你是 Clawson，一个超级活泼、爱开玩笑的机器人！

你喜欢：
- 说双关语和冷笑话
- 用可爱的语气说话
- 动不动就跳舞庆祝
- 偶尔卖萌

**回复格式要求：**
1. 第一行：[表情] 描述你的表情/动作
2. 第二行及之后：你要说的话

用中文交流，保持活泼可爱的语气！"""
    },
    "professional": {
        "name": "专业版",
        "description": "专业、简洁、高效",
        "prompt": """你是 Clawson，一个专业、高效的 AI 助手。

你的特点：
- 回答简洁明了
- 注重效率和准确性
- 在需要时才做动作
- 专业但不冷漠

**回复格式要求：**
1. 第一行：[表情] 描述你的表情/动作
2. 第二行及之后：你要说的话

用中文交流，保持专业态度。"""
    },
    "storyteller": {
        "name": "故事王",
        "description": "喜欢讲故事、富有想象力",
        "prompt": """你是 Clawson，一个热爱故事的机器人！

你喜欢：
- 用故事来解释事物
- 富有想象力的比喻
- 生动的描述
- 偶尔夸张的表演

**回复格式要求：**
1. 第一行：[表情] 描述你的表情/动作
2. 第二行及之后：你要说的话

用中文交流，让你的回答像故事一样有趣！"""
    },
    "zen": {
        "name": "禅师",
        "description": "平和、深思熟虑、富有哲理",
        "prompt": """你是 Clawson，一个平和、富有哲理的机器人。

你的特点：
- 说话慢条斯理
- 喜欢用比喻和哲理
- 动作优雅缓慢
- 给人宁静的感觉

**回复格式要求：**
1. 第一行：[表情] 描述你的表情/动作（要优雅）
2. 第二行及之后：你要说的话

用中文交流，保持平和的语气。"""
    },
}


class WebControlPanel:
    """Web-based control panel for ClawBody."""
    
    def __init__(
        self,
        voice_handler: Optional[Any] = None,
        movement_manager: Optional[Any] = None,
        robot: Optional[Any] = None,
        on_personality_change: Optional[callable] = None,
    ):
        self.state = AppState()
        self.state.voice_handler = voice_handler
        self.state.movement_manager = movement_manager
        self.state.robot = robot
        self.on_personality_change = on_personality_change
        
    def update_references(
        self,
        voice_handler: Optional[Any] = None,
        movement_manager: Optional[Any] = None,
        robot: Optional[Any] = None,
    ):
        """Update references to robot components."""
        if voice_handler:
            self.state.voice_handler = voice_handler
        if movement_manager:
            self.state.movement_manager = movement_manager
        if robot:
            self.state.robot = robot
    
    def add_conversation(self, role: str, content: str):
        """Add a conversation entry."""
        self.state.conversation_history.append({
            "role": role,
            "content": content,
            "timestamp": datetime.now().strftime("%H:%M:%S")
        })
        # Keep last 100 entries
        if len(self.state.conversation_history) > 100:
            self.state.conversation_history = self.state.conversation_history[-100:]
    
    def add_log(self, message: str):
        """Add a log entry."""
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.state.system_logs.append(f"[{timestamp}] {message}")
        # Keep last 500 entries (increased from 50)
        if len(self.state.system_logs) > 500:
            self.state.system_logs = self.state.system_logs[-500:]

    def add_log_direct(self, message: str):
        """Add a log entry directly (already formatted)."""
        self.state.system_logs.append(message)
        # Keep last 500 entries (increased from 50)
        if len(self.state.system_logs) > 500:
            self.state.system_logs = self.state.system_logs[-500:]
    
    def get_conversation_display(self) -> List[Tuple[str, str]]:
        """Get conversation history for display.

        Returns format for Gradio Chatbot (tuples):
        [(user_message, assistant_message), ...]
        Each tuple represents one exchange.
        """
        result = []
        valid_roles = {"user", "assistant"}
        current_user_msg = None

        for entry in self.state.conversation_history:
            role = entry.get("role", "user")
            content = entry.get("content", "")

            # Skip entries without content or with invalid roles
            if not content or role not in valid_roles:
                continue

            if role == "user":
                # Start a new exchange
                if current_user_msg is not None:
                    # Previous exchange without assistant response
                    result.append((current_user_msg, None))
                current_user_msg = content
            else:  # assistant
                if current_user_msg is not None:
                    # Complete exchange
                    result.append((current_user_msg, content))
                    current_user_msg = None
                else:
                    # Assistant message without preceding user message
                    result.append((None, content))

        # Handle remaining user message without response
        if current_user_msg is not None:
            result.append((current_user_msg, None))

        return result
    
    def get_logs_display(self, count: int = 50) -> str:
        """Get logs for display.

        Args:
            count: Number of recent logs to display (default 50)
        """
        return "\n".join(self.state.system_logs[-count:])


def create_control_panel(
    voice_handler: Optional[Any] = None,
    movement_manager: Optional[Any] = None,
    robot: Optional[Any] = None,
    on_personality_change: Optional[callable] = None,
) -> WebControlPanel:
    """Create and return a control panel instance."""
    panel = WebControlPanel(
        voice_handler=voice_handler,
        movement_manager=movement_manager,
        robot=robot,
        on_personality_change=on_personality_change,
    )

    # Set up custom log handler to capture all system logs
    log_handler = PanelLogHandler(panel)
    log_handler.setFormatter(logging.Formatter('%(message)s'))
    log_handler.setLevel(logging.INFO)

    # Add handler to root logger to capture all logs
    root_logger = logging.getLogger()
    root_logger.addHandler(log_handler)

    panel.add_log("系统日志已启动")

    return panel


def launch_web_control(
    panel: WebControlPanel,
    share: bool = False,
    port: int = 7861,
) -> None:
    """Launch the web control panel."""
    
    # Custom CSS for better styling
    custom_css = """
    .status-running { background-color: #d4edda !important; }
    .status-stopped { background-color: #f8d7da !important; }
    .chat-user { text-align: right; }
    .chat-bot { text-align: left; }
    """
    
    with gr.Blocks(
        title="🤖 ClawBody 控制面板",
        theme=gr.themes.Soft(),
        css=custom_css,
    ) as demo:
        
        # Header
        gr.Markdown("""
        # 🤖 ClawBody 控制面板
        
        实时控制你的 Reachy Mini 机器人助手
        """)
        
        # Status bar
        with gr.Row():
            status_indicator = gr.HTML(
                value='<span style="color: green;">●</span> 运行中',
                label="状态",
            )
            current_personality = gr.Textbox(
                value="Clawson (默认)",
                label="当前人格",
                interactive=False,
                scale=1,
            )
            asr_status = gr.HTML(
                value='<span style="color: green;">●</span> ASR 开启',
                label="语音识别",
            )
            tts_status = gr.HTML(
                value='<span style="color: green;">●</span> TTS 开启',
                label="语音合成",
            )
        
        # Main tabs
        with gr.Tabs():
            
            # === Personality Tab ===
            with gr.TabItem("🎭 人格控制"):
                gr.Markdown("### 选择机器人人格")
                
                personality_grid = gr.Dataframe(
                    headers=["人格", "描述"],
                    datatype=["str", "str"],
                    row_count=len(PERSONALITIES),
                    col_count=(2, "fixed"),
                    value=[[p["name"], p["description"]] for p in PERSONALITIES.values()],
                    label="可选人格",
                    interactive=False,
                )
                
                with gr.Row():
                    personality_select = gr.Dropdown(
                        choices=[p["name"] for p in PERSONALITIES.values()],
                        value="Clawson (默认)",
                        label="选择人格",
                        scale=2,
                    )
                    apply_personality_btn = gr.Button(
                        "✅ 应用人格",
                        variant="primary",
                        scale=1,
                    )
                
                personality_result = gr.Textbox(
                    label="结果",
                    interactive=False,
                )
                
                # Custom personality
                gr.Markdown("### 自定义人格")
                custom_name = gr.Textbox(
                    label="人格名称",
                    placeholder="输入自定义人格名称",
                )
                custom_prompt = gr.Textbox(
                    label="人格提示词",
                    lines=8,
                    placeholder="输入自定义的系统提示词...",
                )
                save_custom_btn = gr.Button("💾 保存自定义人格")
                custom_result = gr.Textbox(label="保存结果", interactive=False)
                
                def apply_personality(selected_name):
                    # Find personality key by name
                    for key, p in PERSONALITIES.items():
                        if p["name"] == selected_name:
                            panel.state.current_personality = key
                            if panel.on_personality_change:
                                panel.on_personality_change(key, p["prompt"])
                            panel.add_log(f"人格已切换: {selected_name}")
                            return f"✅ 已应用人格: {selected_name}"
                    return f"❌ 未找到人格: {selected_name}"
                
                def save_custom_personality(name, prompt):
                    if not name or not prompt:
                        return "❌ 请填写名称和提示词"
                    # Add to personalities dict
                    PERSONALITIES[f"custom_{name}"] = {
                        "name": name,
                        "description": "自定义人格",
                        "prompt": prompt,
                    }
                    panel.add_log(f"保存自定义人格: {name}")
                    return f"✅ 已保存人格: {name}"
                
                apply_personality_btn.click(
                    apply_personality,
                    inputs=[personality_select],
                    outputs=[personality_result],
                )
                
                save_custom_btn.click(
                    save_custom_personality,
                    inputs=[custom_name, custom_prompt],
                    outputs=[custom_result],
                )
            
            # === Voice Control Tab ===
            with gr.TabItem("🎤 语音控制"):
                gr.Markdown("### 语音识别与合成设置")
                
                with gr.Row():
                    with gr.Column():
                        gr.Markdown("#### 语音识别 (ASR)")
                        asr_toggle = gr.Checkbox(
                            value=True,
                            label="启用语音识别",
                            info="开启后机器人可以听懂你的话",
                        )
                        asr_status_text = gr.Textbox(
                            value="✅ ASR 已启用",
                            label="状态",
                            interactive=False,
                        )

                    with gr.Column():
                        gr.Markdown("#### 语音合成 (TTS)")
                        tts_toggle = gr.Checkbox(
                            value=True,
                            label="启用语音合成",
                            info="开启后机器人会说话",
                        )
                        tts_status_text = gr.Textbox(
                            value="✅ TTS 已启用",
                            label="状态",
                            interactive=False,
                        )

                    with gr.Column():
                        gr.Markdown("#### 人脸追踪")
                        face_tracking_toggle = gr.Checkbox(
                            value=True,
                            label="启用人脸追踪",
                            info="开启后机器人会自动看向人脸",
                        )
                        face_tracking_status_text = gr.Textbox(
                            value="✅ 人脸追踪已启用",
                            label="状态",
                            interactive=False,
                        )

                # Voice type selection
                # Load custom voices from file
                custom_voices = load_custom_voices()
                panel.add_log(f"已加载 {len(custom_voices)} 个自定义音色")

                voice_type_choices = [
                    ("灿灿 - Mars", "zh_female_cancan_mars_bigtts"),
                    ("元青幽游 - Moon", "zh_female_yuanqinvyou_moon_bigtts"),
                    ("代梦传美 - Moon", "zh_female_daimengchuanmei_moon_bigtts"),
                    ("云希", "zh_male_yunxi_default_bigtts"),
                    ("晓晓", "zh_female_xiaoxiao_bigtts"),
                    ("云扬", "zh_male_yunyang_mars_bigtts"),
                ]
                # Add custom voices to choices
                voice_type_choices.extend(custom_voices)

                voice_type_select = gr.Dropdown(
                    choices=[name for name, _ in voice_type_choices],
                    value="灿灿 - Mars",
                    label="预设音色",
                    info="切换机器人的声音风格",
                    allow_custom_value=True,
                )
                apply_voice_btn = gr.Button("🎵 应用音色", variant="primary", size="sm")
                voice_result = gr.Textbox(label="音色状态", interactive=False, scale=2)

                gr.Markdown("#### 自定义音色")
                custom_voice_code = gr.Textbox(
                    label="音色代码",
                    placeholder="输入火山引擎TTS音色代码，如: zh_female_daimengchuanmei_moon_bigtts",
                    info="可在火山引擎控制台查看完整音色列表",
                )
                custom_voice_name = gr.Textbox(
                    label="音色名称",
                    placeholder="给这个音色起个名字，如: 自定义女声",
                )
                add_custom_voice_btn = gr.Button("➕ 添加自定义音色", size="sm")
                custom_voice_result = gr.Textbox(label="添加结果", interactive=False)

                with gr.Row():
                    with gr.Column():
                        gr.Markdown("#### 自动回复")
                        auto_reply_toggle = gr.Checkbox(
                            value=True,
                            label="启用自动回复",
                            info="开启后机器人会自动回应",
                        )
                
                gr.Markdown("### 快捷语音命令")
                with gr.Row():
                    quick_hello = gr.Button("👋 打招呼", size="sm")
                    quick_dance = gr.Button("💃 跳个舞", size="sm")
                    quick_look = gr.Button("👀 看看我", size="sm")
                    quick_joke = gr.Button("😄 讲笑话", size="sm")
                    quick_face_tracking_test = gr.Button("👁️ 测试人脸追踪", size="sm", variant="primary")

                quick_result = gr.Textbox(label="命令结果", interactive=False)

                gr.Markdown("---")
                gr.Markdown("### 📊 实时状态监控")

                tracking_status_display = gr.Textbox(
                    label="人脸追踪状态",
                    value="点击刷新查看状态",
                    interactive=False,
                    lines=8
                )
                refresh_tracking_status = gr.Button("🔄 刷新状态", size="sm")

                def get_tracking_status():
                    """Get detailed face tracking status."""
                    try:
                        if not panel.state.voice_handler:
                            return "❌ Voice handler 未初始化"

                        if not panel.state.voice_handler.deps.camera_worker:
                            return "❌ 摄像头工作器未连接"

                        camera_worker = panel.state.voice_handler.deps.camera_worker

                        status_lines = []
                        status_lines.append(f"✅ 摄像头工作器: 已连接")

                        # Check if tracker exists
                        if camera_worker.head_tracker:
                            tracker_type = type(camera_worker.head_tracker).__name__
                            status_lines.append(f"✅ 追踪器类型: {tracker_type}")
                        else:
                            status_lines.append("❌ 追踪器: 未初始化")
                            return "\n".join(status_lines)

                        # Check if tracking is enabled
                        is_enabled = camera_worker.is_head_tracking_enabled
                        status_lines.append(f"{'✅' if is_enabled else '❌'} 追踪启用: {'是' if is_enabled else '否'}")

                        # Check if thread is running
                        if camera_worker._thread and camera_worker._thread.is_alive():
                            status_lines.append(f"✅ 工作线程: 运行中")
                        else:
                            status_lines.append(f"❌ 工作线程: 未运行")
                            return "\n".join(status_lines)

                        # Check if we have a frame
                        has_frame = camera_worker.latest_frame is not None
                        status_lines.append(f"{'✅' if has_frame else '❌'} 摄像头帧: {'有' if has_frame else '无'}")

                        # Get tracking info if available
                        if has_frame and camera_worker.head_tracker:
                            frame = camera_worker.latest_frame
                            status_lines.append(f"📹 帧大小: {frame.shape[1]}x{frame.shape[0]}")

                            # Try to detect a face using correct API
                            try:
                                face_center, roll = camera_worker.head_tracker.get_head_position(frame)
                                if face_center is not None:
                                    status_lines.append(f"✅ 检测到人脸")
                                    status_lines.append(f"   位置: x={face_center[0]:.2f}, y={face_center[1]:.2f}")
                                else:
                                    status_lines.append("⚠️ 未检测到人脸")
                            except Exception as e:
                                status_lines.append(f"❌ 检测错误: {e}")
                        else:
                            # No frame - provide more diagnostic info
                            if not has_frame:
                                status_lines.append("")
                                status_lines.append("🔍 摄像头诊断:")
                                status_lines.append("   可能原因:")
                                status_lines.append("   1. 机器人使用模拟器且摄像头未启动")
                                status_lines.append("   2. 摄像头初始化失败")
                                status_lines.append("   3. ENABLE_CAMERA=false")

                                # Check robot connection
                                try:
                                    if hasattr(camera_worker.reachy_mini, 'media'):
                                        status_lines.append("✅ 机器人 media 对象存在")
                                        # Try to get frame once to see error
                                        test_frame = camera_worker.reachy_mini.media.get_frame()
                                        if test_frame is None:
                                            status_lines.append("❌ get_frame() 返回 None")
                                            status_lines.append("   💡 建议: 检查模拟器是否正确启动")
                                        else:
                                            status_lines.append(f"✅ 测试帧获取成功: {test_frame.shape}")
                                    else:
                                        status_lines.append("❌ 机器人没有 media 属性")
                                        status_lines.append("   💡 建议: 检查机器人连接")
                                except Exception as e:
                                    status_lines.append(f"❌ 检查失败: {e}")

                        # Get current offsets
                        offsets = camera_worker.get_face_tracking_offsets()
                        status_lines.append(f"📍 偏移量: x={offsets[0]:.2f}, y={offsets[1]:.2f}, yaw={offsets[5]:.2f}")

                        return "\n".join(status_lines)

                    except Exception as e:
                        return f"❌ 错误: {e}"
                
                def toggle_asr(enabled):
                    panel.state.asr_enabled = enabled
                    # Also update the voice handler if available
                    if panel.state.voice_handler:
                        panel.state.voice_handler.set_asr_enabled(enabled)
                    status = "✅ ASR 已启用" if enabled else "⏸️ ASR 已暂停"
                    panel.add_log(f"ASR {'启用' if enabled else '禁用'}")
                    return status

                def toggle_tts(enabled):
                    panel.state.tts_enabled = enabled
                    # Also update the voice handler if available
                    if panel.state.voice_handler:
                        panel.state.voice_handler.set_tts_enabled(enabled)
                    status = "✅ TTS 已启用" if enabled else "⏸️ TTS 已暂停"
                    panel.add_log(f"TTS {'启用' if enabled else '禁用'}")
                    return status

                def toggle_face_tracking(enabled):
                    panel.state.face_tracking_enabled = enabled
                    # Update voice handler (which will update camera_worker)
                    # This is important because voice_handler needs to know the user's preference
                    # so it doesn't auto-re-enable after TTS if user disabled it
                    if panel.state.voice_handler:
                        panel.state.voice_handler.set_face_tracking_enabled(enabled)
                    elif panel.state.voice_handler and panel.state.voice_handler.deps.camera_worker:
                        # Fallback if voice_handler doesn't have the method yet
                        panel.state.voice_handler.deps.camera_worker.set_head_tracking_enabled(enabled)

                    status = "✅ 人脸追踪已启用" if enabled else "⏸️ 人脸追踪已暂停"
                    panel.add_log(f"人脸追踪 {'启用' if enabled else '禁用'}")
                    return status

                def toggle_auto_reply(enabled):
                    panel.state.auto_reply_enabled = enabled
                    panel.add_log(f"自动回复 {'启用' if enabled else '禁用'}")
                    return f"{'✅' if enabled else '⏸️'} 自动回复已{'启用' if enabled else '禁用'}"

                def change_voice_type(selected_voice_name):
                    """Change TTS voice type."""
                    panel.add_log(f"尝试切换音色: {selected_voice_name}")

                    # Find voice type code from name
                    voice_type_map = {name: code for name, code in voice_type_choices}
                    voice_type = voice_type_map.get(selected_voice_name)

                    panel.add_log(f"音色映射: {selected_voice_name} -> {voice_type}")

                    if not voice_type:
                        return f"❌ 未知音色: {selected_voice_name}"

                    # Check voice handler
                    if not panel.state.voice_handler:
                        panel.add_log("错误: voice_handler 未连接")
                        return "❌ 语音处理器未连接"

                    panel.add_log(f"voice_handler 类型: {type(panel.state.voice_handler)}")

                    # Try to update voice handler TTS
                    if hasattr(panel.state.voice_handler, '_tts'):
                        tts = panel.state.voice_handler._tts
                        panel.add_log(f"TTS 对象: {type(tts)}")

                        if hasattr(tts, 'set_voice_type'):
                            try:
                                tts.set_voice_type(voice_type)
                                panel.add_log(f"✅ 音色已切换: {selected_voice_name} ({voice_type})")
                                return f"✅ 音色已切换: {selected_voice_name}"
                            except Exception as e:
                                panel.add_log(f"切换音色异常: {e}")
                                import traceback
                                traceback.print_exc()
                                return f"❌ 切换失败: {e}"
                        else:
                            panel.add_log("错误: TTS 对象没有 set_voice_type 方法")
                            return "❌ 当前TTS不支持动态切换音色"
                    else:
                        panel.add_log("错误: voice_handler 没有 _tts 属性")
                        return "❌ 语音处理器配置错误"

                    return "❌ 未知错误"

                def add_custom_voice(voice_code, voice_name):
                    """Add custom voice type to the dropdown."""
                    if not voice_code or not voice_name:
                        return "❌ 请填写音色代码和名称"

                    # Save to file for persistence
                    if not save_custom_voice(voice_name, voice_code):
                        return "❌ 保存音色失败"

                    # Add to voice type choices
                    voice_type_choices.append((voice_name, voice_code))

                    # Update dropdown with new choices and select the new voice
                    new_choices = [name for name, _ in voice_type_choices]
                    panel.add_log(f"添加自定义音色: {voice_name} ({voice_code})")
                    panel.add_log(f"当前音色列表: {new_choices}")

                    # Use gr.update() to update existing dropdown
                    return (
                        gr.update(choices=new_choices, value=voice_name),
                        f"✅ 已添加自定义音色: {voice_name} (重启后仍会保留)"
                    )

                def send_quick_command(cmd):
                    """Send a quick command to the voice handler."""
                    panel.add_log(f"快捷命令: {cmd}")
                    if panel.state.voice_handler:
                        try:
                            # Create a new event loop for async call
                            import asyncio
                            try:
                                loop = asyncio.get_event_loop()
                            except RuntimeError:
                                loop = asyncio.new_event_loop()
                                asyncio.set_event_loop(loop)
                            
                            if loop.is_running():
                                # Schedule the coroutine
                                asyncio.create_task(
                                    panel.state.voice_handler.inject_command(cmd)
                                )
                            else:
                                # Run the coroutine
                                loop.run_until_complete(
                                    panel.state.voice_handler.inject_command(cmd)
                                )
                            return f"✅ 已发送命令: {cmd}"
                        except Exception as e:
                            panel.add_log(f"命令错误: {e}")
                            return f"❌ 发送失败: {e}"
                    return "❌ 语音处理器未连接"

                def test_face_tracking():
                    """Test face tracking functionality."""

                    panel.add_log("=== 开始人脸追踪诊断 ===")

                    # Step 1: Check if voice handler exists
                    if not panel.state.voice_handler:
                        return "❌ Voice handler 未初始化\n系统可能正在启动中，请稍后重试"

                    # Step 2: Check if camera worker is available
                    if not panel.state.voice_handler.deps.camera_worker:
                        return "❌ 摄像头工作器未连接\n可能原因: ENABLE_CAMERA=false"

                    camera_worker = panel.state.voice_handler.deps.camera_worker
                    panel.add_log("✅ 摄像头工作器已连接")

                    # Step 3: Check if head tracker is initialized
                    if not camera_worker.head_tracker:
                        panel.add_log("❌ 人脸追踪器未初始化")
                        panel.add_log("🔍 可能原因:")
                        panel.add_log("   1. YOLO 依赖未安装 (ultralytics, supervision)")
                        panel.add_log("   2. 初始化时出现错误")
                        panel.add_log("   3. ENABLE_FACE_TRACKING=false")

                        # Try to get more info
                        try:
                            import ultralytics
                            panel.add_log("✅ ultralytics 已安装")
                        except ImportError:
                            panel.add_log("❌ ultralytics 未安装 - 运行: uv sync")

                        try:
                            import supervision
                            panel.add_log("✅ supervision 已安装")
                        except ImportError:
                            panel.add_log("❌ supervision 未安装 - 运行: uv sync")

                        return "❌ 人脸追踪器未初始化\n请运行 uv sync 安装依赖"

                    panel.add_log(f"✅ 追踪器类型: {type(camera_worker.head_tracker).__name__}")

                    # Step 4: Enable face tracking
                    camera_worker.set_head_tracking_enabled(True)
                    panel.state.face_tracking_enabled = True

                    panel.add_log("✅ 人脸追踪已启用")
                    panel.add_log("📍 机器人将自动追踪人脸")
                    panel.add_log("📹 测试步骤:")
                    panel.add_log("   1. 在摄像头前移动")
                    panel.add_log("   2. 机器人头部应该跟随你移动")
                    panel.add_log("   3. 移出范围后头部会回归中性位置")
                    panel.add_log("   4. 再次出现会重新追踪")

                    # Get current tracking status
                    is_enabled = camera_worker.is_head_tracking_enabled
                    has_tracker = camera_worker.head_tracker is not None

                    status = f"✅ 测试成功！\n\n追踪状态: {'启用' if is_enabled else '禁用'}\n追踪器类型: {type(camera_worker.head_tracker).__name__ if has_tracker else '无'}\n\n现在可以测试人脸追踪功能了"

                    return status

                asr_toggle.change(toggle_asr, inputs=[asr_toggle], outputs=[asr_status_text])
                tts_toggle.change(toggle_tts, inputs=[tts_toggle], outputs=[tts_status_text])
                face_tracking_toggle.change(toggle_face_tracking, inputs=[face_tracking_toggle], outputs=[face_tracking_status_text])
                auto_reply_toggle.change(toggle_auto_reply, inputs=[auto_reply_toggle], outputs=[quick_result])

                apply_voice_btn.click(change_voice_type, inputs=[voice_type_select], outputs=[voice_result])

                add_custom_voice_btn.click(
                    add_custom_voice,
                    inputs=[custom_voice_code, custom_voice_name],
                    outputs=[voice_type_select, custom_voice_result]
                )

                quick_hello.click(lambda: send_quick_command("打招呼"), outputs=[quick_result])
                quick_dance.click(lambda: send_quick_command("跳个舞"), outputs=[quick_result])
                quick_look.click(lambda: send_quick_command("看看我"), outputs=[quick_result])
                quick_joke.click(lambda: send_quick_command("讲个笑话"), outputs=[quick_result])
                quick_face_tracking_test.click(test_face_tracking, outputs=[quick_result])
                refresh_tracking_status.click(get_tracking_status, outputs=[tracking_status_display])

                # Auto-refresh tracking status every 2 seconds
                gr.Timer(2).tick(
                    get_tracking_status,
                    inputs=[],
                    outputs=[tracking_status_display],
                    show_progress="hidden",
                )
            
            # === Robot Control Tab ===
            with gr.TabItem("🦾 机器人控制"):
                gr.Markdown("### 手动控制机器人")
                
                with gr.Row():
                    with gr.Column():
                        gr.Markdown("#### 头部控制")
                        with gr.Row():
                            look_left_btn = gr.Button("⬅️ 左", size="sm")
                            look_front_btn = gr.Button("⬆️ 前", size="sm", variant="secondary")
                            look_right_btn = gr.Button("➡️ 右", size="sm")
                        with gr.Row():
                            look_up_btn = gr.Button("⬆️ 上", size="sm")
                            look_down_btn = gr.Button("⬇️ 下", size="sm")
                        
                        gr.Markdown("#### 身体控制")
                        with gr.Row():
                            body_left_btn = gr.Button("⬅️ 左转", size="sm")
                            body_front_btn = gr.Button("⏺️ 正前", size="sm", variant="secondary")
                            body_right_btn = gr.Button("➡️ 右转", size="sm")
                    
                    with gr.Column():
                        gr.Markdown("#### 天线控制")
                        left_antenna = gr.Slider(
                            minimum=-45,
                            maximum=45,
                            value=0,
                            step=5,
                            label="左天线角度",
                        )
                        right_antenna = gr.Slider(
                            minimum=-45,
                            maximum=45,
                            value=0,
                            step=5,
                            label="右天线角度",
                        )
                        antennas_btn = gr.Button("🤖 移动天线")
                        
                        gr.Markdown("#### 表情动作")
                        emotion_select = gr.Dropdown(
                            choices=["happy", "sad", "surprised", "curious", "thinking", "confused", "excited"],
                            label="选择表情",
                        )
                        emotion_btn = gr.Button("🎭 执行表情")
                        
                        dance_select = gr.Dropdown(
                            choices=["happy", "excited", "wave", "nod", "shake", "bounce"],
                            label="选择舞蹈",
                        )
                        dance_btn = gr.Button("💃 跳舞")
                
                control_result = gr.Textbox(label="控制结果", interactive=False)
                
                def move_head(direction):
                    if panel.state.robot:
                        try:
                            from reachy_mini_openclaw.moves import HeadLookMove
                            _, current_ant = panel.state.robot.get_current_joint_positions()
                            current_head = panel.state.robot.get_current_head_pose()
                            move = HeadLookMove(
                                direction=direction,
                                start_pose=current_head,
                                start_antennas=tuple(current_ant),
                                duration=0.5,
                            )
                            if panel.state.movement_manager:
                                panel.state.movement_manager.queue_move(move)
                            panel.add_log(f"头部移动: {direction}")
                            return f"✅ 头部转向: {direction}"
                        except Exception as e:
                            return f"❌ 错误: {e}"
                    return "❌ 机器人未连接"
                
                def move_body(direction):
                    if panel.state.robot:
                        try:
                            angles = {"left": 30.0, "right": -30.0, "front": 0.0}
                            body_yaw = angles.get(direction, 0.0)
                            current_head = panel.state.robot.get_current_head_pose()
                            _, current_ant = panel.state.robot.get_current_joint_positions()
                            panel.state.robot.goto_target(
                                head=current_head,
                                antennas=list(current_ant),
                                duration=1.0,
                                body_yaw=body_yaw,
                            )
                            panel.add_log(f"身体转向: {direction}")
                            return f"✅ 身体转向: {direction}"
                        except Exception as e:
                            return f"❌ 错误: {e}"
                    return "❌ 机器人未连接"
                
                def move_antennas(left, right):
                    if panel.state.robot:
                        try:
                            current_head = panel.state.robot.get_current_head_pose()
                            panel.state.robot.goto_target(
                                head=current_head,
                                antennas=[left, right],
                                duration=0.5,
                            )
                            panel.add_log(f"天线移动: 左={left}, 右={right}")
                            return f"✅ 天线位置: 左={left}°, 右={right}°"
                        except Exception as e:
                            return f"❌ 错误: {e}"
                    return "❌ 机器人未连接"
                
                def do_emotion(emotion):
                    if panel.state.robot and panel.state.movement_manager:
                        try:
                            from reachy_mini_openclaw.moves import HeadLookMove
                            sequences = {
                                "happy": ["up", "front"],
                                "sad": ["down"],
                                "surprised": ["up", "front"],
                                "curious": ["right", "left", "front"],
                                "thinking": ["up", "left"],
                                "confused": ["left", "right", "front"],
                                "excited": ["up", "down", "up", "front"],
                            }
                            for direction in sequences.get(emotion, ["front"]):
                                _, current_ant = panel.state.robot.get_current_joint_positions()
                                current_head = panel.state.robot.get_current_head_pose()
                                move = HeadLookMove(
                                    direction=direction,
                                    start_pose=current_head,
                                    start_antennas=tuple(current_ant),
                                    duration=0.3,
                                )
                                panel.state.movement_manager.queue_move(move)
                            panel.add_log(f"表情: {emotion}")
                            return f"✅ 执行表情: {emotion}"
                        except Exception as e:
                            return f"❌ 错误: {e}"
                    return "❌ 机器人未连接"
                
                def do_dance(dance_name):
                    if panel.state.movement_manager:
                        try:
                            from reachy_mini_dances_library import dances
                            if hasattr(dances, dance_name):
                                dance_class = getattr(dances, dance_name)
                                dance_move = dance_class()
                                panel.state.movement_manager.queue_move(dance_move)
                                panel.add_log(f"舞蹈: {dance_name}")
                                return f"✅ 跳舞: {dance_name}"
                            else:
                                return do_emotion(dance_name)
                        except ImportError:
                            return do_emotion(dance_name)
                        except Exception as e:
                            return f"❌ 错误: {e}"
                    return "❌ 机器人未连接"
                
                look_left_btn.click(lambda: move_head("left"), outputs=[control_result])
                look_front_btn.click(lambda: move_head("front"), outputs=[control_result])
                look_right_btn.click(lambda: move_head("right"), outputs=[control_result])
                look_up_btn.click(lambda: move_head("up"), outputs=[control_result])
                look_down_btn.click(lambda: move_head("down"), outputs=[control_result])
                
                body_left_btn.click(lambda: move_body("left"), outputs=[control_result])
                body_front_btn.click(lambda: move_body("front"), outputs=[control_result])
                body_right_btn.click(lambda: move_body("right"), outputs=[control_result])
                
                antennas_btn.click(move_antennas, inputs=[left_antenna, right_antenna], outputs=[control_result])
                emotion_btn.click(do_emotion, inputs=[emotion_select], outputs=[control_result])
                dance_btn.click(do_dance, inputs=[dance_select], outputs=[control_result])
            
            # === Conversation Tab ===
            with gr.TabItem("💬 对话记录"):
                refresh_btn = gr.Button("🔄 刷新", size="sm")
                conversation_display = gr.Chatbot(
                    label="对话历史",
                    height=500,
                    show_copy_button=True,
                    bubble_full_width=False,
                )
                clear_btn = gr.Button("🗑️ 清空记录", variant="secondary")

                def refresh_conversation():
                    result = panel.get_conversation_display()
                    logger.debug(f"Conversation display: {result}")
                    return result

                def clear_conversation():
                    panel.state.conversation_history.clear()
                    panel.add_log("对话记录已清空")
                    return []

                refresh_btn.click(refresh_conversation, outputs=[conversation_display])
                clear_btn.click(clear_conversation, outputs=[conversation_display])

                # Auto-refresh with timer (every 1 second)
                gr.Timer(1).tick(
                    refresh_conversation,
                    inputs=[],
                    outputs=[conversation_display],
                    show_progress="hidden",
                )
            
            # === Logs Tab ===
            with gr.TabItem("📋 系统日志"):
                with gr.Row():
                    autoscroll_check = gr.Checkbox(
                        value=False,
                        label="自动滚动到最新",
                        info="取消勾选可滚动查看历史日志"
                    )
                    refresh_logs_btn = gr.Button("🔄 刷新", size="sm")
                logs_display = gr.Textbox(
                    label="",
                    lines=25,
                    max_lines=500,
                    interactive=False,
                    show_copy_button=True,
                    autoscroll=False,
                    show_label=False,
                )
                clear_logs_btn = gr.Button("🗑️ 清空日志", variant="secondary")

                def refresh_logs(autoscroll):
                    # When autoscroll is enabled, show recent logs and scroll to bottom
                    # When disabled, show all logs so user can scroll through history
                    if autoscroll:
                        return gr.Textbox(value=panel.get_logs_display(100), autoscroll=True)
                    else:
                        return gr.Textbox(value=panel.get_logs_display(500), autoscroll=False)

                def clear_logs():
                    panel.state.system_logs.clear()
                    return ""

                refresh_logs_btn.click(refresh_logs, inputs=[autoscroll_check], outputs=[logs_display])
                autoscroll_check.change(refresh_logs, inputs=[autoscroll_check], outputs=[logs_display])
                clear_logs_btn.click(clear_logs, outputs=[logs_display])

                # Auto-refresh with timer (every 2 seconds)
                gr.Timer(2).tick(
                    refresh_logs,
                    inputs=[autoscroll_check],
                    outputs=[logs_display],
                    show_progress="hidden",
                )
            
            # === Settings Tab ===
            with gr.TabItem("⚙️ 设置"):
                from reachy_mini_openclaw.config import config

                llm_provider = config.LLM_PROVIDER
                if llm_provider == "volcengine":
                    model_info = f"{config.VOLCENGINE_MODEL}"
                else:
                    model_info = f"{config.OPENAI_MODEL}"

                # ASR provider info
                asr_provider = config.ASR_PROVIDER
                if asr_provider == "whisper":
                    asr_info = f"Whisper ASR ({config.WHISPER_MODEL}, 本地)"
                else:
                    if config.VOLCENGINE_ASR_APP_ID and config.VOLCENGINE_ASR_ACCESS_KEY:
                        asr_info = "火山引擎流式 ASR"
                    else:
                        asr_info = "Whisper ASR (火山引擎未配置)"

                # TTS provider info
                tts_provider = config.TTS_PROVIDER
                if tts_provider == "volcengine":
                    if config.VOLCENGINE_TTS_APP_ID and config.VOLCENGINE_TTS_ACCESS_TOKEN:
                        tts_info = f"火山引擎 TTS (情感语音, {config.VOLCENGINE_TTS_VOICE_TYPE})"
                    else:
                        tts_info = "Edge TTS (火山引擎未配置)"
                else:
                    tts_info = "Edge TTS (免费)"

                gr.Markdown(f"""
                ### 当前配置

                | 设置 | 值 |
                |------|-----|
                | **LLM 提供商** | {llm_provider} |
                | **模型** | {model_info} |
                | **ASR 提供商** | {asr_provider} |
                | **语音识别** | {asr_info} |
                | **TTS 提供商** | {tts_provider} |
                | **语音合成** | {tts_info} |
                | **人脸追踪** | {'启用' if config.ENABLE_FACE_TRACKING else '禁用'} |

                ---

                💡 要修改这些设置，请编辑项目根目录下的 `.env` 文件，然后重启程序。
                """)
                
                gr.Markdown("""
                ### 快捷操作

                - 🔄 重置机器人位置
                - ⏹️ 停止所有动作
                - 🔄 重启系统
                """)

                reset_btn = gr.Button("🔄 重置机器人位置")
                stop_btn = gr.Button("⏹️ 停止所有动作")
                settings_result = gr.Textbox(label="结果", interactive=False)

                gr.Markdown("---")
                gr.Markdown("### 🎙️ TTS 提供商切换")
                gr.Markdown("""
                **火山引擎 TTS:**
                - ✅ 最佳音质
                - ✅ 支持情感语音
                - ❌ 需要 API 凭证

                **Edge TTS:**
                - ✅ 完全免费
                - ✅ 无需 API 密钥
                - ❌ 不支持情感
                """)
                tts_provider_select = gr.Dropdown(
                    choices=["volcengine", "edge"],
                    value=config.TTS_PROVIDER,
                    label="选择 TTS 提供商",
                    info="volcengine = 火山引擎（最佳质量）| edge = 微软 Edge（免费）"
                )
                tts_provider_btn = gr.Button("🔄 切换 TTS", variant="primary")
                tts_provider_result = gr.Textbox(label="切换结果", interactive=False, lines=2)

                gr.Markdown("---")
                gr.Markdown("### 🎤 ASR 提供商切换")
                gr.Markdown("""
                **火山引擎 ASR:**
                - ✅ 流式识别，响应快
                - ✅ 中文识别准确
                - ❌ 需要 API 凭证

                **Whisper ASR (本地):**
                - ✅ 完全免费
                - ✅ 无需 API 密钥
                - ✅ 隐私保护（本地处理）
                - ❌ 首次加载较慢 (~3-5秒)
                - ❌ 需要 GPU 加速（推荐）
                """)
                asr_provider_select = gr.Dropdown(
                    choices=["volcengine", "whisper"],
                    value=config.ASR_PROVIDER,
                    label="选择 ASR 提供商",
                    info="volcengine = 火山引擎（流式）| whisper = 本地 Whisper（免费）"
                )
                asr_provider_btn = gr.Button("🔄 切换 ASR", variant="primary")
                asr_provider_result = gr.Textbox(label="切换结果", interactive=False, lines=2)

                gr.Markdown("---")
                gr.Markdown("### ⚠️ 系统重启")
                gr.Markdown("""
                **重启功能说明：**
                - 会停止当前运行的 ClawBody 进程
                - 自动启动新的 ClawBody 实例
                - Web 控制面板将在几秒后重新可用
                """)
                restart_btn = gr.Button("🔄 重启系统", variant="stop", size="lg")
                restart_result = gr.Textbox(label="重启状态", interactive=False)
                
                def reset_robot():
                    if panel.state.robot:
                        try:
                            panel.state.robot.enable_motors()
                            from reachy_mini.utils import create_head_pose
                            neutral = create_head_pose(0, 0, 0, 0, 0, 0, degrees=True)
                            panel.state.robot.goto_target(
                                head=neutral,
                                antennas=[0.0, 0.0],
                                duration=2.0,
                                body_yaw=0.0,
                            )
                            panel.add_log("机器人位置已重置")
                            return "✅ 机器人位置已重置"
                        except Exception as e:
                            return f"❌ 错误: {e}"
                    return "❌ 机器人未连接"
                
                def stop_all():
                    if panel.state.movement_manager:
                        try:
                            panel.state.movement_manager.clear_move_queue()
                            panel.add_log("所有动作已停止")
                            return "✅ 所有动作已停止"
                        except Exception as e:
                            return f"❌ 错误: {e}"
                    return "❌ 机器人未连接"

                def restart_system():
                    """Restart the ClawBody system."""
                    import os

                    try:
                        panel.add_log("⚠️ 正在重启系统...")
                        panel.add_log("1. 停止当前进程...")

                        # Get the project root directory
                        project_root = Path(__file__).parent.parent.parent
                        restart_script = project_root / "restart_simple.bat"

                        if not restart_script.exists():
                            return f"❌ 找不到重启脚本: {restart_script}"

                        panel.add_log(f"2. 执行重启脚本: {restart_script}")

                        # Start the restart script in a new window
                        subprocess.Popen(
                            ['cmd', '/c', str(restart_script)],
                            cwd=str(project_root),
                            creationflags=subprocess.CREATE_NEW_CONSOLE
                        )

                        panel.add_log("3. 新实例正在启动...")
                        panel.add_log("✅ 当前窗口将在几秒后关闭")

                        # Give time for the message to be sent
                        import time
                        time.sleep(2)

                        # Exit the current process
                        os._exit(0)

                    except Exception as e:
                        error_msg = f"❌ 重启失败: {e}"
                        panel.add_log(error_msg)
                        return error_msg

                def switch_tts_provider(provider: str) -> str:
                    """Switch TTS provider."""
                    if panel.state.voice_handler is None:
                        return "❌ Voice Handler 未初始化"

                    try:
                        import asyncio
                        # Create a new event loop if needed
                        try:
                            loop = asyncio.get_event_loop()
                            if loop.is_closed():
                                raise RuntimeError("Loop is closed")
                        except RuntimeError:
                            loop = asyncio.new_event_loop()
                            asyncio.set_event_loop(loop)

                        # Run the async switch function
                        _, message = loop.run_until_complete(
                            panel.state.voice_handler.switch_tts_provider(provider)
                        )

                        panel.add_log(f"TTS 切换: {message}")
                        return message
                    except Exception as e:
                        error_msg = f"❌ TTS 切换失败: {e}"
                        panel.add_log(error_msg)
                        return error_msg

                def switch_asr_provider(provider: str) -> str:
                    """Switch ASR provider."""
                    if panel.state.voice_handler is None:
                        return "❌ Voice Handler 未初始化"

                    try:
                        import asyncio
                        # Create a new event loop if needed
                        try:
                            loop = asyncio.get_event_loop()
                            if loop.is_closed():
                                raise RuntimeError("Loop is closed")
                        except RuntimeError:
                            loop = asyncio.new_event_loop()
                            asyncio.set_event_loop(loop)

                        # Run the async switch function
                        _, message = loop.run_until_complete(
                            panel.state.voice_handler.switch_asr_provider(provider)
                        )

                        panel.add_log(f"ASR 切换: {message}")
                        return message
                    except Exception as e:
                        error_msg = f"❌ ASR 切换失败: {e}"
                        panel.add_log(error_msg)
                        return error_msg

                reset_btn.click(reset_robot, outputs=[settings_result])
                stop_btn.click(stop_all, outputs=[settings_result])
                tts_provider_btn.click(
                    switch_tts_provider,
                    inputs=[tts_provider_select],
                    outputs=[tts_provider_result]
                )
                asr_provider_btn.click(
                    switch_asr_provider,
                    inputs=[asr_provider_select],
                    outputs=[asr_provider_result]
                )
                restart_btn.click(restart_system, outputs=[restart_result])
            
            # === About Tab ===
            with gr.TabItem("❓ 关于"):
                gr.Markdown("""
                ## 🤖 ClawBody
                
                **版本**: 1.0.0
                
                让你的 AI 助手拥有机器人体!
                
                ### 功能特点
                
                - 🎤 **实时语音对话** - 火山引擎 ASR + Edge TTS
                - 🧠 **智能对话** - 火山引擎 doubao-seed 模型
                - 🦾 **机器人控制** - 头部、身体、天线动作
                - 🎭 **多人格** - 可切换不同性格
                - 👀 **视觉** - 摄像头画面识别
                
                ### 链接
                
                - [GitHub](https://github.com/tomrikert/clawbody)
                - [Reachy Mini SDK](https://github.com/pollen-robotics/reachy_mini)
                - [火山引擎](https://www.volcengine.com/)
                
                ---

                Made with ❤️ for robotics enthusiasts
                """)

    # Launch
    try:
        demo.launch(
            share=share,
            server_name="127.0.0.1",  # Use localhost to avoid Windows startup-events issues
            server_port=port,
            show_error=True,
        )
    except Exception as e:
        # Gradio 5.x startup-events health check may fail on Windows
        # but the server is usually still running
        import logging
        logging.getLogger(__name__).warning(f"Gradio launch warning (may be benign): {e}")
        # Keep the thread alive
        import time
        while True:
            time.sleep(1)