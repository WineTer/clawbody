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

import cv2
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
    asr_enabled: bool = False  # Default disabled to prevent false triggers
    tts_enabled: bool = False  # Default disabled
    face_tracking_enabled: bool = False  # Default disabled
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

    # Custom CSS for modern styling
    custom_css = """
    /* Main container */
    .main {
        max-width: 1400px !important;
    }

    /* Status indicators */
    .status-running { background-color: #d4edda !important; }
    .status-stopped { background-color: #f8d7da !important; }

    /* Chat bubbles */
    .chat-user { text-align: right; }
    .chat-bot { text-align: left; }

    /* Card styling */
    .card {
        border-radius: 12px;
        box-shadow: 0 2px 8px rgba(0,0,0,0.1);
        padding: 16px;
        margin-bottom: 16px;
    }

    /* Quick action buttons */
    .quick-btn {
        min-width: 100px;
    }

    /* Status badge */
    .status-badge {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        padding: 4px 12px;
        border-radius: 20px;
        font-size: 14px;
    }
    .status-online { background: #dcfce7; color: #166534; }
    .status-offline { background: #fee2e2; color: #991b1b; }

    /* Control buttons grid */
    .control-grid {
        display: grid;
        grid-template-columns: repeat(3, 1fr);
        gap: 8px;
        max-width: 300px;
    }

    /* Recording button pulse */
    @keyframes pulse {
        0% { box-shadow: 0 0 0 0 rgba(239, 68, 68, 0.7); }
        70% { box-shadow: 0 0 0 10px rgba(239, 68, 68, 0); }
        100% { box-shadow: 0 0 0 0 rgba(239, 68, 68, 0); }
    }
    .recording-pulse {
        animation: pulse 1.5s infinite;
    }
    """

    # Create theme
    theme = gr.themes.Soft(
        primary_hue="indigo",
        secondary_hue="slate",
        neutral_hue="slate",
    )

    with gr.Blocks(
        title="🤖 ClawBody 控制面板",
        theme=theme,
        css=custom_css,
    ) as demo:

        # Compact Header
        with gr.Row():
            gr.Markdown("""
            # 🤖 ClawBody
            """)
            with gr.Column(scale=3):
                pass  # Spacer
            status_indicator = gr.HTML(
                value='<span class="status-badge status-online">● 在线</span>',
                elem_classes=["status-badge"],
            )

        # Main tabs with new structure
        with gr.Tabs():

            # ========================================
            # 🏠 首页 - 仪表盘
            # ========================================
            with gr.TabItem("🏠 首页"):
                gr.Markdown("## 📊 仪表盘")

                with gr.Row():
                    # 左侧：摄像头预览
                    with gr.Column(scale=2):
                        with gr.Row():
                            gr.Markdown("### 📹 摄像头")
                            camera_preview_toggle = gr.Checkbox(
                                value=False,
                                label="启用预览",
                                info="关闭可节省资源",
                                scale=0,
                            )

                        camera_image = gr.Image(
                            label="",
                            show_label=False,
                            interactive=False,
                            streaming=True,
                            mirror_webcam=False,
                        )

                        # Camera preview state (disabled by default)
                        panel._camera_preview_enabled = False

                        def toggle_camera_preview(enabled):
                            """Toggle camera preview on/off."""
                            panel._camera_preview_enabled = enabled
                            if enabled:
                                return gr.Image(value=None)
                            else:
                                return gr.Image(value=None)

                        def get_camera_frame():
                            """Get current camera frame for display."""
                            # Check if preview is enabled
                            if not getattr(panel, '_camera_preview_enabled', False):
                                return None

                            try:
                                if panel.state.voice_handler is None:
                                    return None
                                deps = getattr(panel.state.voice_handler, 'deps', None)
                                if deps is None:
                                    return None
                                camera_worker = getattr(deps, 'camera_worker', None)
                                if camera_worker is None:
                                    return None
                                frame = camera_worker.get_latest_frame()
                                if frame is not None:
                                    # Convert BGR to RGB for Gradio display
                                    frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                                return frame
                            except Exception as e:
                                logger.debug(f"Camera frame error: {e}")
                                return None

                        camera_preview_toggle.change(
                            toggle_camera_preview,
                            inputs=[camera_preview_toggle],
                            outputs=[camera_image],
                        )

                        # Auto-refresh camera (20 FPS - realistic for Gradio Web UI)
                        gr.Timer(0.05).tick(
                            get_camera_frame,
                            outputs=[camera_image],
                            show_progress="hidden",
                        )

                    # 右侧：状态信息
                    with gr.Column(scale=1):
                        gr.Markdown("### 📊 系统状态")

                        dashboard_status = gr.HTML(label="")

                        def update_dashboard():
                            """Update dashboard status display."""
                            status_items = []

                            # Robot connection
                            if panel.state.robot:
                                status_items.append("🤖 **机器人**: ✅ 已连接")
                            else:
                                status_items.append("🤖 **机器人**: ❌ 未连接")

                            # ASR status
                            if panel.state.asr_enabled:
                                status_items.append("🎤 **语音识别**: ✅ 开启")
                            else:
                                status_items.append("🎤 **语音识别**: ⏹️ 关闭")

                            # TTS status
                            if panel.state.tts_enabled:
                                status_items.append("🔊 **语音合成**: ✅ 开启")
                            else:
                                status_items.append("🔊 **语音合成**: ⏹️ 关闭")

                            # Face tracking
                            if panel.state.face_tracking_enabled:
                                status_items.append("👀 **人脸追踪**: ✅ 开启")
                            else:
                                status_items.append("👀 **人脸追踪**: ⏹️ 关闭")

                            # Current personality
                            personality_name = PERSONALITIES.get(panel.state.current_personality, {}).get("name", panel.state.current_personality)
                            status_items.append(f"🎭 **当前人格**: {personality_name}")

                            # Conversation count
                            msg_count = len(panel.state.conversation_history)
                            status_items.append(f"💬 **对话消息**: {msg_count} 条")

                            html = "<div style='line-height: 2;'>"
                            for item in status_items:
                                html += f"<p>{item}</p>"
                            html += "</div>"
                            return html

                        gr.Timer(2).tick(
                            update_dashboard,
                            outputs=[dashboard_status],
                            show_progress="hidden",
                        )

                # 快速操作
                gr.Markdown("### 🎯 快速操作")
                with gr.Row():
                    quick_hello = gr.Button("👋 打招呼", size="lg", variant="primary")
                    quick_dance = gr.Button("💃 跳舞", size="lg")
                    quick_look = gr.Button("👀 看我", size="lg")
                    quick_joke = gr.Button("😂 讲笑话", size="lg")

                quick_result = gr.Textbox(label="结果", interactive=False, lines=2)

                # Quick command handlers
                def send_quick_command(cmd):
                    if panel.state.voice_handler:
                        try:
                            loop = asyncio.new_event_loop()
                            asyncio.set_event_loop(loop)
                            if loop.is_running():
                                asyncio.run_coroutine_threadsafe(
                                    panel.state.voice_handler.inject_command(cmd),
                                    loop
                                )
                            else:
                                loop.run_until_complete(
                                    panel.state.voice_handler.inject_command(cmd)
                                )
                            return f"✅ 已发送: {cmd}"
                        except Exception as e:
                            return f"❌ 发送失败: {e}"
                    return "❌ 语音处理器未连接"

                quick_hello.click(lambda: send_quick_command("打招呼"), outputs=[quick_result])
                quick_dance.click(lambda: send_quick_command("跳个舞"), outputs=[quick_result])
                quick_look.click(lambda: send_quick_command("看看我"), outputs=[quick_result])
                quick_joke.click(lambda: send_quick_command("讲个笑话"), outputs=[quick_result])

            # ========================================
            # 💬 对话 - 对话记录 + 快捷命令
            # ========================================
            with gr.TabItem("💬 对话"):
                gr.Markdown("## 💬 对话记录")

                conversation_display = gr.Chatbot(
                    label="",
                    height=500,
                    show_copy_button=True,
                    bubble_full_width=False,
                )

                with gr.Row():
                    refresh_conversation_btn = gr.Button("🔄 刷新", size="sm")
                    clear_conversation_btn = gr.Button("🗑️ 清空", variant="secondary", size="sm")

                def refresh_conversation():
                    return panel.get_conversation_display()

                def clear_conversation():
                    panel.state.conversation_history.clear()
                    panel.add_log("对话记录已清空")
                    return []

                refresh_conversation_btn.click(refresh_conversation, outputs=[conversation_display])
                clear_conversation_btn.click(clear_conversation, outputs=[conversation_display])

                gr.Timer(1).tick(
                    refresh_conversation,
                    outputs=[conversation_display],
                    show_progress="hidden",
                )

            # ========================================
            # 🎭 人格 - 人格选择和自定义
            # ========================================
            with gr.TabItem("🎭 人格"):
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

            # ========================================
            # 🦾 控制 - 机器人控制
            # ========================================
            with gr.TabItem("🦾 控制"):
                gr.Markdown("### 手动控制机器人")

                with gr.Row():
                    # 左侧：控制按钮
                    with gr.Column(scale=1):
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

                        gr.Markdown("#### 天线控制")
                        with gr.Row():
                            left_antenna = gr.Slider(
                                minimum=-45,
                                maximum=45,
                                value=0,
                                step=5,
                                label="左天线",
                                scale=1,
                            )
                            right_antenna = gr.Slider(
                                minimum=-45,
                                maximum=45,
                                value=0,
                                step=5,
                                label="右天线",
                                scale=1,
                            )
                        antennas_btn = gr.Button("🤖 移动天线", size="sm")

                        gr.Markdown("#### 表情动作")
                        with gr.Row():
                            emotion_select = gr.Dropdown(
                                choices=["happy", "sad", "surprised", "curious", "thinking", "confused", "excited"],
                                label="表情",
                                scale=1,
                            )
                            emotion_btn = gr.Button("🎭 执行", size="sm", scale=0)

                        with gr.Row():
                            dance_select = gr.Dropdown(
                                choices=["happy", "excited", "wave", "nod", "shake", "bounce"],
                                label="舞蹈",
                                scale=1,
                            )
                            dance_btn = gr.Button("💃 跳舞", size="sm", scale=0)

                        control_result = gr.Textbox(label="控制结果", interactive=False, lines=2)

                    # 右侧：摄像头预览
                    with gr.Column(scale=1):
                        with gr.Row():
                            gr.Markdown("#### 📹 摄像头预览")
                            control_camera_toggle = gr.Checkbox(
                                value=False,
                                label="启用",
                                scale=0,
                            )

                        control_camera_image = gr.Image(
                            label="",
                            show_label=False,
                            interactive=False,
                            streaming=True,
                            mirror_webcam=False,
                            height=350,
                        )

                        # Control page camera preview state (disabled by default)
                        panel._control_camera_enabled = False

                        def toggle_control_camera(enabled):
                            """Toggle control page camera preview."""
                            panel._control_camera_enabled = enabled
                            return None

                        def get_control_camera_frame():
                            """Get camera frame for control page."""
                            if not getattr(panel, '_control_camera_enabled', False):
                                return None
                            try:
                                if panel.state.voice_handler is None:
                                    return None
                                deps = getattr(panel.state.voice_handler, 'deps', None)
                                if deps is None:
                                    return None
                                camera_worker = getattr(deps, 'camera_worker', None)
                                if camera_worker is None:
                                    return None
                                frame = camera_worker.get_latest_frame()
                                if frame is not None:
                                    # Convert BGR to RGB for Gradio display
                                    frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                                return frame
                            except Exception as e:
                                return None

                        control_camera_toggle.change(
                            toggle_control_camera,
                            inputs=[control_camera_toggle],
                            outputs=[control_camera_image],
                        )

                        # Auto-refresh camera (20 FPS - realistic for Gradio Web UI)
                        gr.Timer(0.05).tick(
                            get_control_camera_frame,
                            outputs=[control_camera_image],
                            show_progress="hidden",
                        )
                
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
                            import numpy as np
                            current_head = panel.state.robot.get_current_head_pose()
                            panel.state.robot.goto_target(
                                head=current_head,
                                antennas=[np.deg2rad(left), np.deg2rad(right)],
                                duration=0.5,
                            )
                            panel.add_log(f"天线移动: 左={left}°, 右={right}°")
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

            # === Video Recording Tab ===
            with gr.TabItem("📹 视频录制"):
                gr.Markdown("### 录制带声音的视频")
                gr.Markdown("录制摄像头画面和麦克风音频，保存为 MP4 文件")

                with gr.Row():
                    record_start_btn = gr.Button("🔴 开始录制", variant="primary", size="lg")
                    record_stop_btn = gr.Button("⏹️ 停止录制", variant="secondary", size="lg", interactive=False)

                recording_status = gr.Textbox(
                    label="录制状态",
                    value="待命中",
                    interactive=False,
                )

                recording_info = gr.Markdown("""
                **录制信息:**
                - 视频帧率: 20 FPS
                - 音频采样率: 16 kHz
                - 保存目录: `recordings/`
                """)

                recordings_list = gr.Dataframe(
                    headers=["文件名", "创建时间"],
                    label="已录制的视频",
                    interactive=False,
                )

                refresh_recordings_btn = gr.Button("🔄 刷新列表")

                # Video recorder instance (initialized lazily)
                panel._video_recorder = None

                def get_video_recorder():
                    """Get or create video recorder instance."""
                    if panel._video_recorder is None:
                        if panel.state.voice_handler and panel.state.voice_handler.deps.camera_worker:
                            from reachy_mini_openclaw.video_recorder import VideoRecorder
                            panel._video_recorder = VideoRecorder(
                                camera_worker=panel.state.voice_handler.deps.camera_worker,
                                output_dir=str(Path(__file__).parent.parent.parent / "recordings")
                            )
                    return panel._video_recorder

                def start_recording():
                    recorder = get_video_recorder()
                    if recorder is None:
                        return "❌ 录像器未初始化 (摄像头未连接)", gr.Button(interactive=True), gr.Button(interactive=False)

                    if recorder.is_recording:
                        return "⚠️ 已经在录制中", gr.Button(interactive=False), gr.Button(interactive=True)

                    output_path = recorder.start_recording()
                    panel.add_log(f"开始录制视频: {output_path}")
                    return f"🔴 录制中...\n保存到: {output_path}", gr.Button(interactive=False), gr.Button(interactive=True)

                def stop_recording():
                    recorder = get_video_recorder()
                    if recorder is None:
                        return "❌ 录像器未初始化", gr.Button(interactive=True), gr.Button(interactive=False)

                    if not recorder.is_recording:
                        return "⚠️ 未在录制", gr.Button(interactive=True), gr.Button(interactive=False)

                    output_path = recorder.stop_recording()
                    panel.add_log(f"录制完成: {output_path}")

                    if output_path:
                        return f"✅ 录制完成!\n保存到: {output_path}", gr.Button(interactive=True), gr.Button(interactive=False)
                    else:
                        return "❌ 录制失败", gr.Button(interactive=True), gr.Button(interactive=False)

                def list_recordings():
                    """List all recorded videos."""
                    recordings_dir = Path(__file__).parent.parent.parent / "recordings"
                    if not recordings_dir.exists():
                        return []

                    files = []
                    for f in sorted(recordings_dir.glob("*.mp4"), key=lambda x: x.stat().st_mtime, reverse=True):
                        mtime = datetime.fromtimestamp(f.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
                        files.append([f.name, mtime])

                    return files[:20]  # Show last 20 recordings

                def update_recording_status():
                    """Update recording status display."""
                    recorder = get_video_recorder()
                    if recorder is None:
                        return "待命中 (摄像头未连接)"

                    status = recorder.get_recording_status()
                    if status["is_recording"]:
                        duration = status.get("duration_seconds", 0)
                        return f"🔴 录制中... {int(duration)}秒, {status['video_frames']}帧"
                    else:
                        return "待命中"

                record_start_btn.click(
                    start_recording,
                    outputs=[recording_status, record_start_btn, record_stop_btn]
                )

                record_stop_btn.click(
                    stop_recording,
                    outputs=[recording_status, record_start_btn, record_stop_btn]
                )

                refresh_recordings_btn.click(list_recordings, outputs=[recordings_list])

                # Auto-refresh recording status every second
                gr.Timer(1).tick(
                    update_recording_status,
                    outputs=[recording_status],
                    show_progress="hidden",
                )

                # Auto-refresh recordings list every 5 seconds
                gr.Timer(5).tick(
                    list_recordings,
                    outputs=[recordings_list],
                    show_progress="hidden",
                )

            # ========================================
            # 📋 日志
            # ========================================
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
            
            # ========================================
            # ⚙️ 设置
            # ========================================
            with gr.TabItem("⚙️ 设置"):
                gr.Markdown("## ⚙️ 系统设置")

                # 功能开关
                gr.Markdown("### 🎛️ 功能开关")
                with gr.Row():
                    with gr.Column(scale=1):
                        asr_toggle = gr.Checkbox(
                            value=False,
                            label="🎤 语音识别 (ASR)",
                            info="开启后机器人可以听懂你的话",
                        )
                        asr_status_text = gr.Textbox(value="⏸️ 已暂停", interactive=False, show_label=False)

                    with gr.Column(scale=1):
                        tts_toggle = gr.Checkbox(
                            value=False,
                            label="🔊 语音合成 (TTS)",
                            info="开启后机器人会说话",
                        )
                        tts_status_text = gr.Textbox(value="⏸️ 已暂停", interactive=False, show_label=False)

                    with gr.Column(scale=1):
                        face_tracking_toggle = gr.Checkbox(
                            value=False,
                            label="👀 人脸追踪",
                            info="开启后机器人会自动看向人脸",
                        )
                        face_tracking_status_text = gr.Textbox(value="⏸️ 已暂停", interactive=False, show_label=False)

                    with gr.Column(scale=1):
                        auto_reply_toggle = gr.Checkbox(
                            value=True,
                            label="💬 自动回复",
                            info="开启后机器人会自动回应",
                        )
                        auto_reply_status_text = gr.Textbox(value="✅ 已启用", interactive=False, show_label=False)

                # Toggle functions
                def toggle_asr(enabled):
                    logger.info(f"toggle_asr called with: {enabled}")
                    try:
                        panel.state.asr_enabled = enabled
                        if panel.state.voice_handler:
                            panel.state.voice_handler.set_asr_enabled(enabled)
                        status = "✅ 已启用" if enabled else "⏸️ 已暂停"
                        panel.add_log(f"ASR {'启用' if enabled else '禁用'}")
                        return status
                    except Exception as e:
                        logger.error(f"toggle_asr error: {e}")
                        return f"❌ 错误: {e}"

                def toggle_tts(enabled):
                    try:
                        panel.state.tts_enabled = enabled
                        if panel.state.voice_handler:
                            panel.state.voice_handler.set_tts_enabled(enabled)
                        status = "✅ 已启用" if enabled else "⏸️ 已暂停"
                        panel.add_log(f"TTS {'启用' if enabled else '禁用'}")
                        return status
                    except Exception as e:
                        logger.error(f"toggle_tts error: {e}")
                        return f"❌ 错误: {e}"

                def toggle_face_tracking(enabled):
                    try:
                        logger.info(f"toggle_face_tracking called with: {enabled}")
                        panel.state.face_tracking_enabled = enabled

                        # Try voice handler first
                        if panel.state.voice_handler:
                            logger.info("Setting face tracking via voice_handler")
                            panel.state.voice_handler.set_face_tracking_enabled(enabled)
                        # Fallback: try camera_worker directly
                        elif hasattr(panel.state, 'camera_worker') and panel.state.camera_worker:
                            logger.info("Setting face tracking via camera_worker")
                            panel.state.camera_worker.set_head_tracking_enabled(enabled)

                        status = "✅ 已启用" if enabled else "⏸️ 已暂停"
                        panel.add_log(f"人脸追踪 {'启用' if enabled else '禁用'}")
                        return status
                    except Exception as e:
                        logger.error(f"toggle_face_tracking error: {e}")
                        return f"❌ 错误: {e}"

                def toggle_auto_reply(enabled):
                    panel.state.auto_reply_enabled = enabled
                    panel.add_log(f"自动回复 {'启用' if enabled else '禁用'}")
                    return "✅ 已启用" if enabled else "⏸️ 已暂停"

                asr_toggle.change(fn=toggle_asr, inputs=[asr_toggle], outputs=[asr_status_text])
                tts_toggle.change(toggle_tts, inputs=[tts_toggle], outputs=[tts_status_text])
                face_tracking_toggle.change(toggle_face_tracking, inputs=[face_tracking_toggle], outputs=[face_tracking_status_text])
                auto_reply_toggle.change(toggle_auto_reply, inputs=[auto_reply_toggle], outputs=[auto_reply_status_text])

                gr.Markdown("---")

                # 配置信息
                from reachy_mini_openclaw.config import config

                llm_provider = config.LLM_PROVIDER
                if llm_provider == "volcengine":
                    model_info = f"{config.VOLCENGINE_MODEL}"
                else:
                    model_info = f"{config.OPENAI_MODEL}"

                asr_provider = config.ASR_PROVIDER
                asr_info = f"火山引擎流式 ASR" if asr_provider == "volcengine" else f"Whisper ({config.WHISPER_MODEL})"

                tts_provider = config.TTS_PROVIDER
                tts_info = f"火山引擎 TTS" if tts_provider == "volcengine" else "Edge TTS"

                gr.Markdown(f"""
                ### 📋 当前配置

                | 设置 | 值 |
                |------|-----|
                | **LLM** | {llm_provider} ({model_info}) |
                | **ASR** | {asr_info} |
                | **TTS** | {tts_info} |

                💡 修改配置: 编辑 `.env` 文件后重启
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

                    logger.info("restart_system called")
                    try:
                        panel.add_log("⚠️ 正在重启系统...")
                        panel.add_log("1. 停止当前进程...")

                        # Get the project root directory
                        project_root = Path(__file__).parent.parent.parent
                        restart_script = project_root / "restart_simple.bat"

                        logger.info(f"Looking for restart script: {restart_script}")

                        if not restart_script.exists():
                            error_msg = f"❌ 找不到重启脚本: {restart_script}"
                            logger.error(error_msg)
                            return error_msg

                        panel.add_log(f"2. 执行重启脚本: {restart_script}")
                        logger.info(f"Executing restart script: {restart_script}")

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
                        logger.info("Exiting current process...")
                        os._exit(0)

                    except Exception as e:
                        error_msg = f"❌ 重启失败: {e}"
                        logger.error(f"restart_system error: {e}", exc_info=True)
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