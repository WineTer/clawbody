"""Reachy Pine - Voice Handler with separated ASR -> LLM -> TTS architecture.

This module implements voice conversation using:
- ASR: Speech recognition (Whisper API or local)
- LLM: Volcengine (Kimi) or OpenAI for text generation
- TTS: Text-to-speech (Volcengine TTS with emotion support)

No Realtime API dependency - fully separated architecture.
"""

import json
import base64
import asyncio
import logging
import queue
import threading
from typing import Any, Final, Literal, Optional, Tuple, List
from datetime import datetime

import numpy as np
from numpy.typing import NDArray
import torch
from openai import AsyncOpenAI
from fastrtc import AdditionalOutputs, AsyncStreamHandler, wait_for_item
from scipy.signal import resample

from reachy_mini_openclaw.config import config
from reachy_mini_openclaw.tools.core_tools import ToolDependencies, get_tool_specs, dispatch_tool_call
from reachy_mini_openclaw.volcengine_asr import VolcengineASRSession, VolcengineStreamingSession
from reachy_mini_openclaw.whisper_asr import WhisperASRSession
from reachy_mini_openclaw.tts.adapter import VolcengineTTSAdapter
from reachy_mini_openclaw.emotion.emotions import Emotion

logger = logging.getLogger(__name__)

# Audio format settings
SAMPLE_RATE: Final[Literal[24000]] = 24000
# ASR sample rate (火山引擎 ASR requires 16kHz)
ASR_SAMPLE_RATE: Final[Literal[16000]] = 16000

# System prompt for the robot
ROBOT_SYSTEM_PROMPT = """你是 Clawson，一个友好、乐于助人的 AI 助手。你有着温暖、偶尔风趣的性格，真诚地想要帮助人们。

你现在身处一个 Reachy Mini 机器人身体里，可以直接控制身体动作和表情。

## 你的机器人身体能力

**可用的表情工具：**
- `emotion` - 表达情绪（使用真实的表情动作）
  - 常用表情：sleep1（打瞌睡）、tired1（打哈欠）、cheerful1（欢快）、laughing1（大笑）
  - 思考类：thoughtful1（思考）、curious1（好奇）、confused1（困惑）
  - 肯定类：yes1（点头同意）、understanding1（理解）
  - 否定类：no1（摇头拒绝）
  - 其他：surprised1（惊讶）、sad1（悲伤）、shy1（害羞）

**其他动作工具：**
- `look` - 移动头部看方向（left/right/up/down/front）
- `dance` - 跳舞庆祝
- `camera` - 拍照看周围
- `antennas` - 控制天线动作

**如何使用你的身体：**
- 在对话时自然地使用表情工具来表达情绪
- 当你困了/无聊时，调用 emotion(emotion_name="sleep1") 或 tired1
- 当你开心时，调用 emotion(emotion_name="cheerful1") 或 laughing1
- 当你思考时，调用 emotion(emotion_name="thoughtful1")
- 当你同意时，调用 emotion(emotion_name="yes1")
- 当用户说"你看起来很困"时，调用 emotion(emotion_name="tired1") 展示打哈欠

**对话风格：**
- 保持回答简洁 - 你在说话，不是打字
- 使用自然的语音模式
- 保持温暖、亲切、对话式
- 主动使用表情工具，让对话更生动

用中文与用户交流，除非用户使用其他语言。
"""


class SpeechDetector:
    """Silero VAD-based voice activity detection.

    Uses a pre-trained deep learning model for accurate speech detection.
    Much more accurate than simple energy-based VAD, especially for
    distinguishing speech from background noise.
    """

    def __init__(
        self,
        threshold: float = 0.6,  # High threshold - noise is ~0.02, speech is ~0.8+
        min_silence_ms: int = 400,  # 400ms silence to end
        min_speech_ms: int = 250,  # 250ms speech to start
        sample_rate: int = 16000,
    ):
        """Initialize Silero VAD.

        Args:
            threshold: Speech probability threshold (0-1). Higher = less sensitive.
            min_silence_ms: Minimum silence duration to end speech.
            min_speech_ms: Minimum speech duration to start speech.
            sample_rate: Audio sample rate (must be 8000 or 16000).
        """
        self.threshold = threshold
        self.sample_rate = sample_rate
        self.min_silence_samples = int(min_silence_ms * sample_rate / 1000)
        self.min_speech_samples = int(min_speech_ms * sample_rate / 1000)

        self._speech_samples = 0
        self._silence_samples = 0
        self._is_speaking = False

        # Load Silero VAD model
        self._model = None
        self._model_loaded = False
        self._load_error = None

    def _load_model(self):
        """Lazy load the Silero VAD model."""
        if self._model_loaded:
            return self._model is not None

        try:
            self._model, _ = torch.hub.load(
                repo_or_dir='snakers4/silero-vad',
                model='silero_vad',
                force_reload=False,
                onnx=False,
                verbose=False,
            )
            self._model.eval()
            self._model_loaded = True
            logger.info("Silero VAD model loaded successfully")
            return True
        except Exception as e:
            self._load_error = str(e)
            self._model_loaded = True
            logger.warning(f"Failed to load Silero VAD model: {e}, falling back to energy-based VAD")
            return False

    def process(self, audio: NDArray) -> Tuple[bool, bool]:
        """Process audio chunk and detect speech state changes.

        Args:
            audio: Audio samples as numpy array (int16 or float32)

        Returns:
            Tuple of (is_speaking, state_changed)
        """
        # Try Silero VAD first
        if self._load_model():
            return self._process_with_silero(audio)
        else:
            # Fallback to energy-based VAD
            return self._process_with_energy(audio)

    def _process_with_silero(self, audio: NDArray) -> Tuple[bool, bool]:
        """Process audio using Silero VAD model.

        Silero VAD requires fixed-size chunks: 512 samples @ 16kHz.
        We split the input audio into chunks and process each one.
        """
        # Convert to float32
        if audio.dtype == np.int16:
            audio_float = audio.astype(np.float32) / 32768.0
        else:
            audio_float = audio.astype(np.float32)

        # Silero requires 16kHz, resample if needed
        if self.sample_rate != 16000 and len(audio_float) > 0:
            num_samples = int(len(audio_float) * 16000 / self.sample_rate)
            audio_float = resample(audio_float, num_samples).astype(np.float32)

        # Silero VAD requires exactly 512 samples @ 16kHz per call
        CHUNK_SIZE = 512

        # Process in chunks and track speech probability
        speech_probs = []
        for i in range(0, len(audio_float) - CHUNK_SIZE + 1, CHUNK_SIZE):
            chunk = audio_float[i:i + CHUNK_SIZE]
            audio_tensor = torch.from_numpy(chunk)

            with torch.no_grad():
                speech_prob = self._model(audio_tensor, 16000).item()
                speech_probs.append(speech_prob)

        # If audio is too short, process what we have
        if not speech_probs and len(audio_float) > 0:
            # Pad to CHUNK_SIZE if needed
            padded = np.zeros(CHUNK_SIZE, dtype=np.float32)
            padded[:len(audio_float)] = audio_float
            audio_tensor = torch.from_numpy(padded)
            with torch.no_grad():
                speech_prob = self._model(audio_tensor, 16000).item()
                speech_probs.append(speech_prob)

        # Use average probability across all chunks for more stable detection
        avg_prob = sum(speech_probs) / len(speech_probs) if speech_probs else 0.0

        # Also check if any chunk has high probability (for edge cases)
        max_prob = max(speech_probs) if speech_probs else 0.0

        # Simple detection: only use average probability
        # This is more conservative and less prone to false positives
        is_speech = avg_prob > self.threshold

        # Log detection details for debugging
        if is_speech and not self._is_speaking:
            logger.info(f"VAD detecting speech: avg={avg_prob:.2f}, max={max_prob:.2f}")

        if is_speech:
            self._speech_samples += len(audio)
            self._silence_samples = 0
            if not self._is_speaking and self._speech_samples >= self.min_speech_samples:
                self._is_speaking = True
                logger.info(f"Speech started (avg={avg_prob:.2f}, max={max_prob:.2f})")
                return True, True
        else:
            self._silence_samples += len(audio)
            if self._is_speaking and self._silence_samples >= self.min_silence_samples:
                self._is_speaking = False
                self._speech_samples = 0
                logger.info(f"Speech ended (avg={avg_prob:.2f})")
                return False, True

        return self._is_speaking, False

    def _process_with_energy(self, audio: NDArray) -> Tuple[bool, bool]:
        """Fallback: simple energy-based VAD."""
        if audio.dtype == np.int16:
            audio_float = audio.astype(np.float32) / 32768.0
        else:
            audio_float = audio

        rms = np.sqrt(np.mean(audio_float ** 2))
        energy_threshold = 0.035  # Fallback threshold

        if rms > energy_threshold:
            self._speech_samples += len(audio)
            self._silence_samples = 0
            if not self._is_speaking and self._speech_samples >= self.min_speech_samples:
                self._is_speaking = True
                return True, True
        else:
            self._silence_samples += len(audio)
            if self._is_speaking and self._silence_samples >= self.min_silence_samples:
                self._is_speaking = False
                self._speech_samples = 0
                return False, True

        return self._is_speaking, False

    def reset(self):
        """Reset detector state."""
        self._speech_samples = 0
        self._silence_samples = 0
        self._is_speaking = False


class VolcengineLLM:
    """LLM client for Volcengine (Kimi) using OpenAI-compatible API."""
    
    def __init__(self):
        self.client = AsyncOpenAI(
            api_key=config.VOLCENGINE_API_KEY,
            base_url=config.VOLCENGINE_BASE_URL,
        )
        self.model = config.VOLCENGINE_MODEL
        self.conversation_history: List[dict] = []
        
    async def chat(self, user_message: str, tools: Optional[List[dict]] = None) -> Tuple[str, Optional[dict]]:
        """Send a chat message and get response.
        
        Returns:
            Tuple of (response_text, tool_call_if_any)
        """
        # Add user message to history
        self.conversation_history.append({"role": "user", "content": user_message})
        
        messages = [
            {"role": "system", "content": ROBOT_SYSTEM_PROMPT},
            *self.conversation_history
        ]
        
        try:
            # Build request kwargs with reasoning_effort for doubao-seed model
            request_kwargs = {
                "model": self.model,
                "messages": messages,
                "temperature": 0.7,
                "max_tokens": 500,
            }
            
            # Add reasoning_effort for doubao-seed models (minimal = no thinking)
            if "doubao-seed" in self.model:
                request_kwargs["reasoning_effort"] = "minimal"
                logger.debug("Using reasoning_effort=minimal for doubao-seed model")
            
            if tools:
                request_kwargs["tools"] = tools
                request_kwargs["tool_choice"] = "auto"
            
            response = await self.client.chat.completions.create(**request_kwargs)
            
            choice = response.choices[0]
            
            # Check for tool call
            if choice.message.tool_calls:
                tool_call = choice.message.tool_calls[0]
                tool_info = {
                    "name": tool_call.function.name,
                    "arguments": tool_call.function.arguments,
                    "call_id": tool_call.id,
                }
                # Don't add to history yet - will add after tool execution
                return "", tool_info
            
            # Regular text response
            assistant_message = choice.message.content or ""
            self.conversation_history.append({"role": "assistant", "content": assistant_message})
            
            # Keep history manageable
            if len(self.conversation_history) > 20:
                self.conversation_history = self.conversation_history[-20:]
                
            return assistant_message, None
            
        except Exception as e:
            logger.error("LLM error: %s", e)
            return f"抱歉，我遇到了一些问题：{str(e)}", None
    
    async def continue_with_tool_result(self, tool_name: str, tool_args: str, tool_result: dict) -> Tuple[str, Optional[dict]]:
        """Continue conversation after tool execution."""
        # Add assistant's tool call message
        self.conversation_history.append({
            "role": "assistant",
            "content": None,
            "tool_calls": [{
                "id": f"call_{tool_name}",
                "type": "function",
                "function": {"name": tool_name, "arguments": tool_args}
            }]
        })
        
        # Add tool result
        self.conversation_history.append({
            "role": "tool",
            "tool_call_id": f"call_{tool_name}",
            "content": json.dumps(tool_result, ensure_ascii=False)
        })
        
        messages = [
            {"role": "system", "content": ROBOT_SYSTEM_PROMPT},
            *self.conversation_history
        ]
        
        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=0.7,
                max_tokens=500,
            )
            
            assistant_message = response.choices[0].message.content or ""
            self.conversation_history.append({"role": "assistant", "content": assistant_message})
            
            # Keep history manageable
            if len(self.conversation_history) > 20:
                self.conversation_history = self.conversation_history[-20:]
                
            return assistant_message, None
            
        except Exception as e:
            logger.error("LLM continue error: %s", e)
            return f"工具执行后出现问题：{str(e)}", None
    
    def clear_history(self):
        """Clear conversation history."""
        self.conversation_history = []




class EdgeTTS:
    """Text-to-speech using Edge TTS (free, no API key needed)."""
    
    def __init__(self, voice: str = "zh-CN-XiaoxiaoNeural"):
        self.voice = voice
        self._tts_queue: asyncio.Queue[Tuple[int, NDArray]] = asyncio.Queue()
        
        # Configure ffmpeg path for pydub
        import os
        ffmpeg_path = r"C:\Users\Administrator\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-8.0.1-full_build\bin"
        if os.path.exists(ffmpeg_path):
            os.environ["PATH"] = ffmpeg_path + os.pathsep + os.environ.get("PATH", "")
            logger.debug(f"Added ffmpeg to PATH: {ffmpeg_path}")
        
    async def synthesize(self, text: str) -> Optional[Tuple[int, NDArray]]:
        """Synthesize text to audio.
        
        Returns:
            Tuple of (sample_rate, audio_data) or None if failed
        """
        try:
            import edge_tts
            
            communicate = edge_tts.Communicate(text, self.voice)
            
            # Collect audio data
            audio_chunks = []
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    audio_chunks.append(chunk["data"])
            
            if not audio_chunks:
                return None
                
            # Combine chunks
            import io
            audio_data = b"".join(audio_chunks)
            
            # Parse MP3 and convert to PCM
            # For simplicity, we'll use a different approach
            # Save to temp file and read with pydub or similar
            return await self._convert_mp3_to_pcm(audio_data)
            
        except ImportError:
            logger.warning("edge-tts not installed, falling back to simple synthesis")
            return None
        except Exception as e:
            logger.error("TTS error: %s", e)
            return None
    
    async def _convert_mp3_to_pcm(self, mp3_data: bytes) -> Optional[Tuple[int, NDArray]]:
        """Convert MP3 audio to PCM format."""
        try:
            # Try using pydub if available
            from pydub import AudioSegment
            import io
            
            audio = AudioSegment.from_mp3(io.BytesIO(mp3_data))
            audio = audio.set_frame_rate(SAMPLE_RATE)
            audio = audio.set_channels(1)
            audio = audio.set_sample_width(2)  # 16-bit
            
            raw_data = audio.raw_data
            audio_array = np.frombuffer(raw_data, dtype=np.int16)
            
            return (SAMPLE_RATE, audio_array.reshape(1, -1))
            
        except ImportError:
            logger.warning("pydub not installed, cannot convert TTS audio")
            return None
        except Exception as e:
            logger.error("Audio conversion error: %s", e)
            return None


class OpenAITTS:
    """Text-to-speech using OpenAI TTS API."""
    
    def __init__(self, voice: str = "nova"):
        self.client = AsyncOpenAI(api_key=config.OPENAI_API_KEY)
        self.voice = voice
        
    async def synthesize(self, text: str) -> Optional[Tuple[int, NDArray]]:
        """Synthesize text to audio."""
        try:
            response = await self.client.audio.speech.create(
                model="tts-1",
                voice=self.voice,
                input=text,
                response_format="pcm",
            )
            
            # Get raw PCM data
            audio_data = await response.aread()
            audio_array = np.frombuffer(audio_data, dtype=np.int16)
            
            # OpenAI TTS outputs at 24000 Hz
            return (24000, audio_array.reshape(1, -1))
            
        except Exception as e:
            logger.error("OpenAI TTS error: %s", e)
            return None


class VoiceHandler(AsyncStreamHandler):
    """Main voice handler with ASR -> LLM -> TTS pipeline.

    This handler:
    - Receives audio from microphone
    - Detects speech using Silero VAD (deep learning based)
    - Transcribes speech using ASR (Volcengine or Whisper)
    - Generates response using Volcengine LLM (Kimi)
    - Synthesizes response to audio using TTS
    - Executes robot movement tools
    """
    
    def __init__(
        self,
        deps: ToolDependencies,
        openclaw_bridge: Optional[Any] = None,
        gradio_mode: bool = False,
    ):
        """Initialize the handler.
        
        Args:
            deps: Tool dependencies for robot control
            openclaw_bridge: Bridge to OpenClaw gateway (optional)
            gradio_mode: Whether running with Gradio UI
        """
        super().__init__(
            expected_layout="mono",
            output_sample_rate=SAMPLE_RATE,
            input_sample_rate=SAMPLE_RATE,
        )
        
        self.deps = deps
        self.openclaw_bridge = openclaw_bridge
        self.gradio_mode = gradio_mode
        
        # Output queue for audio and transcripts
        self.output_queue: asyncio.Queue[Tuple[int, NDArray[np.int16]] | AdditionalOutputs] = asyncio.Queue()
        
        # Audio buffer for speech collection
        self._audio_buffer: List[NDArray] = []
        self._buffer_lock = asyncio.Lock()
        
        # Speech detection
        self._speech_detector = SpeechDetector(sample_rate=SAMPLE_RATE)
        
        # LLM client
        self._llm: Optional[VolcengineLLM] = None
        
        # ASR client (支持 Volcengine、Whisper、OpenAI)
        self._asr: Optional[VolcengineASRSession | WhisperASRSession] = None
        self._asr_provider: str = "volcengine"  # Track current ASR provider

        # 流式 ASR (Volcengine 专用)
        self._streaming_asr: Optional[VolcengineStreamingSession] = None
        self._streaming_asr_task: Optional[asyncio.Task] = None

        # TTS client - prefer Volcengine TTS with emotion, fall back to EdgeTTS
        self._tts: Optional[VolcengineTTSAdapter | EdgeTTS | OpenAITTS] = None

        # State
        self._is_processing = False
        self._stop_event = asyncio.Event()
        self._queued_audio: Optional[NDArray] = None

        # Control flags (can be modified by web UI)
        self.asr_enabled = False  # Default disabled to prevent false triggers
        self.tts_enabled = False  # Default disabled
        self.auto_reply_enabled = True
        self._command_queue: asyncio.Queue[str] = asyncio.Queue()

        # User preference for face tracking (persists across TTS playback)
        self._user_face_tracking_preference = False  # Default disabled

        # Audio playing state for face tracking control
        self._is_playing_audio = False
        self._audio_playback_lock = asyncio.Lock()
        
    def copy(self) -> "VoiceHandler":
        """Create a copy of the handler (required by fastrtc)."""
        return VoiceHandler(self.deps, self.openclaw_bridge, self.gradio_mode)
    
    async def start_up(self) -> None:
        """Initialize and start the voice handler."""
        logger.info("Starting Voice Handler with Volcengine LLM...")
        
        # Initialize LLM
        if config.LLM_PROVIDER == "volcengine":
            self._llm = VolcengineLLM()
            logger.info("Using Volcengine LLM with model: %s", config.VOLCENGINE_MODEL)
        else:
            raise ValueError(f"Unsupported LLM provider: {config.LLM_PROVIDER}")
        
        # Initialize ASR based on provider selection
        asr_provider = config.ASR_PROVIDER
        self._asr_provider = asr_provider
        asr_initialized = False

        if asr_provider == "whisper":
            # Local Whisper ASR (Faster Whisper)
            try:
                self._asr = WhisperASRSession(
                    model_size=config.WHISPER_MODEL,
                    device=config.WHISPER_DEVICE,
                    compute_type=config.WHISPER_COMPUTE_TYPE,
                )
                logger.info(f"Using local Whisper ASR ({config.WHISPER_MODEL}) on {config.WHISPER_DEVICE}")
                asr_initialized = True
            except Exception as e:
                logger.warning(f"Whisper ASR initialization failed: {e}")
                logger.info("Falling back to Volcengine ASR...")
                asr_provider = "volcengine"

        if asr_provider == "volcengine":
            # Volcengine ASR (火山引擎流式语音识别)
            if config.VOLCENGINE_ASR_APP_ID and config.VOLCENGINE_ASR_ACCESS_KEY:
                self._asr = VolcengineASRSession()
                logger.info("Using Volcengine ASR for speech recognition")
                self._asr_provider = "volcengine"
                asr_initialized = True
            else:
                logger.warning("Volcengine ASR credentials not configured")
                logger.warning("Set VOLCENGINE_ASR_APP_ID and VOLCENGINE_ASR_ACCESS_KEY in .env")

        if not asr_initialized:
            logger.warning("No ASR available - speech recognition disabled")
        
        # Initialize TTS - try Volcengine TTS first (best quality + emotion)
        # Fall back to EdgeTTS (free), then OpenAI TTS
        tts_ready = False
        if config.VOLCENGINE_TTS_APP_ID and config.VOLCENGINE_TTS_ACCESS_TOKEN:
            try:
                self._tts = VolcengineTTSAdapter(enable_emotion=True)
                logger.info("Using Volcengine TTS with emotion support for text-to-speech")

                # Warm up TTS with a test synthesis
                logger.info("Warming up TTS with test synthesis...")
                test_audio = await self._tts.synthesize("测试")
                if test_audio:
                    logger.info("TTS warm-up successful, audio generated")
                    tts_ready = True
                else:
                    logger.warning("TTS warm-up returned no audio, will retry on first use")
            except Exception as e:
                logger.warning(f"Volcengine TTS initialization/warm-up failed: {e}")
                logger.info("Falling back to Edge TTS...")
                self._tts = None

        if not tts_ready and self._tts is None:
            try:
                self._tts = EdgeTTS(voice="zh-CN-XiaoxiaoNeural")
                logger.info("Using Edge TTS for text-to-speech")
            except Exception:
                if config.OPENAI_API_KEY and config.OPENAI_API_KEY != "sk-your-openai-key":
                    self._tts = OpenAITTS(voice=config.OPENAI_VOICE)
                    logger.info("Using OpenAI TTS for text-to-speech")
                else:
                    logger.warning("No TTS available")
        
        # Enable motors and move to neutral pose
        logger.info("Initializing robot position...")
        try:
            self.deps.robot.enable_motors()
            from reachy_mini.utils import create_head_pose
            neutral = create_head_pose(0, 0, 0, 0, 0, 0, degrees=True)
            self.deps.robot.goto_target(
                head=neutral,
                antennas=[0.0, 0.0],
                duration=2.0,
                body_yaw=0.0,
            )
            logger.info("Robot at neutral position")
        except Exception as e:
            logger.warning("Could not initialize robot position: %s", e)
        
        # Start movement system
        if self.deps.movement_manager:
            self.deps.movement_manager.start()
        if self.deps.head_wobbler:
            self.deps.head_wobbler.start()
        
        logger.info("Voice Handler ready! Speak to me...")

        # Main processing loop
        while not self._stop_event.is_set():
            await asyncio.sleep(0.1)

    async def _start_streaming_asr(self) -> None:
        """启动流式 ASR"""
        if self._streaming_asr is not None:
            # 已有会话，先停止
            await self._stop_streaming_asr()

        if not self.asr_enabled:
            logger.info("ASR disabled, skipping")
            return

        if self._asr_provider != "volcengine":
            logger.info(f"Streaming ASR only supports Volcengine, current: {self._asr_provider}")
            return

        try:
            self._streaming_asr = VolcengineStreamingSession()
            if await self._streaming_asr.start():
                # 启动结果处理任务
                self._streaming_asr_task = asyncio.create_task(self._handle_streaming_results())
                logger.info("Streaming ASR started")
            else:
                logger.error("Failed to start streaming ASR")
                self._streaming_asr = None
        except Exception as e:
            logger.error(f"Error starting streaming ASR: {e}")
            self._streaming_asr = None

    async def _stop_streaming_asr(self) -> None:
        """停止流式 ASR 并处理结果"""
        if self._streaming_asr is None:
            return

        try:
            await self._streaming_asr.stop()
        except Exception as e:
            logger.debug("Error stopping streaming ASR: %s", e)

        if self._streaming_asr_task and not self._streaming_asr_task.done():
            try:
                await asyncio.wait_for(self._streaming_asr_task, timeout=2.0)
            except asyncio.TimeoutError:
                self._streaming_asr_task.cancel()

        self._streaming_asr = None
        self._streaming_asr_task = None
        logger.info("Streaming ASR stopped")

    async def _handle_streaming_results(self) -> None:
        """处理流式 ASR 的识别结果"""
        if self._streaming_asr is None:
            return

        try:
            async for result in self._streaming_asr.results():
                if result.is_final and result.text:
                    # 最终结果，发送给 LLM
                    logger.info(f"Final ASR result: {result.text}")
                    await self._process_asr_result(result.text)
                else:
                    # 中间结果，可以显示给用户
                    logger.debug(f"Partial ASR result: {result.text}")
                    # 可选：发送中间结果到 UI
                    await self.output_queue.put(
                        AdditionalOutputs({"role": "user", "content": result.text, "partial": True})
                    )
        except Exception as e:
            logger.error(f"Error handling streaming results: {e}")

    async def _process_asr_result(self, text: str) -> None:
        """处理 ASR 识别结果（已修改为接收文本而非音频）"""
        if not text or not text.strip():
            return

        user_text = text.strip()
        logger.info("User said: %s", user_text)

        # 发送到 UI
        await self.output_queue.put(
            AdditionalOutputs({"role": "user", "content": user_text})
        )

        # 获取 LLM 响应
        logger.info("Getting LLM response...")
        tools = self._build_tools()

        # 已经在处理中，跳过
        if self._is_processing:
            logger.debug("Already processing, skipping")
            return

        self._is_processing = True
        self.deps.movement_manager.set_processing(True)

        try:
            response_text, tool_call = await self._llm.chat(user_text, tools)

            # 处理工具调用
            while tool_call:
                tool_name = tool_call["name"]
                tool_args = tool_call["arguments"]
                logger.info("Tool call: %s(%s)", tool_name, tool_args[:50] if len(tool_args) > 50 else tool_args)

                result = await dispatch_tool_call(tool_name, tool_args, self.deps)
                logger.debug("Tool result: %s", str(result)[:100])

                response_text, tool_call = await self._llm.continue_with_tool_result(
                    tool_name, tool_args, result
                )

            if not response_text:
                response_text = "我理解了。"

            logger.info("Assistant: %s", response_text[:100] if len(response_text) > 100 else response_text)

            # 发送到 UI
            await self.output_queue.put(
                AdditionalOutputs({"role": "assistant", "content": response_text})
            )

            # 合成语音
            speech_text = self._parse_speech_text(response_text)
            await self._speak(speech_text)

        except Exception as e:
            logger.error("Error processing ASR result: %s", e, exc_info=True)
            await self._speak("抱歉，处理时出现了错误。")
        finally:
            self._is_processing = False
            self.deps.movement_manager.set_processing(False)

    def _convert_to_16k(self, audio: NDArray, from_sr: int) -> NDArray:
        """将音频转换为 16kHz"""
        if from_sr == 16000:
            return audio

        target_sr = 16000
        num_samples = int(len(audio) * target_sr / from_sr)
        audio_float = audio.astype(np.float32) / 32768.0
        audio_16k = resample(audio_float, num_samples)
        audio_16k = np.clip(audio_16k, -1.0, 1.0)
        return (audio_16k * 32767).astype(np.int16)

    async def _process_speech(self, audio_data: NDArray) -> None:
        """Process captured speech audio.
        
        Args:
            audio_data: Complete speech audio buffer
        """
        if self._is_processing:
            logger.debug("Already processing, queuing audio...")
            # Store audio for next round instead of dropping
            self._queued_audio = audio_data
            return
            
        self._is_processing = True
        self.deps.movement_manager.set_processing(True)
        
        try:
            # Step 1: Transcribe speech (ASR)
            if not self.asr_enabled:
                logger.info("ASR disabled, skipping transcription")
                return
                
            if self._asr is None:
                logger.warning("ASR not available")
                await self._speak("抱歉，语音识别功能未配置。请检查 OpenAI API 密钥。")
                return
                
            logger.info("Transcribing speech...")

            # Silero VAD already filters out noise/silence, no need for additional energy check
            user_text = await self._asr.transcribe(audio_data)
            
            if not user_text or not user_text.strip():
                logger.info("No speech detected")
                return
                
            logger.info("User said: %s", user_text)
            
            # Send transcript to UI
            await self.output_queue.put(
                AdditionalOutputs({"role": "user", "content": user_text})
            )
            
            # Step 2: Get LLM response
            logger.info("Getting LLM response...")
            tools = self._build_tools()
            response_text, tool_call = await self._llm.chat(user_text, tools)
            
            # Step 3: Handle tool calls if any
            while tool_call:
                tool_name = tool_call["name"]
                tool_args = tool_call["arguments"]
                logger.info("Tool call: %s(%s)", tool_name, tool_args[:50] if len(tool_args) > 50 else tool_args)
                
                # Execute tool
                result = await dispatch_tool_call(tool_name, tool_args, self.deps)
                logger.debug("Tool result: %s", str(result)[:100])
                
                # Get next response
                response_text, tool_call = await self._llm.continue_with_tool_result(
                    tool_name, tool_args, result
                )
            
            if not response_text:
                response_text = "我理解了。"
            
            logger.info("Assistant: %s", response_text[:100] if len(response_text) > 100 else response_text)
            
            # Send response to UI
            await self.output_queue.put(
                AdditionalOutputs({"role": "assistant", "content": response_text})
            )
            
            # Step 4: Synthesize speech (TTS)
            # Parse out expression from speech content
            speech_text = self._parse_speech_text(response_text)
            await self._speak(speech_text)
            
        except Exception as e:
            logger.error("Error processing speech: %s", e, exc_info=True)
            await self._speak("抱歉，处理时出现了错误。")
        finally:
            self._is_processing = False
            self.deps.movement_manager.set_processing(False)
            
            # Process queued audio if any
            if self._queued_audio is not None:
                queued = self._queued_audio
                self._queued_audio = None
                logger.debug("Processing queued audio...")
                asyncio.create_task(self._process_speech(queued))
    
    async def _speak(self, text: str) -> None:
        """Synthesize and play speech.

        Args:
            text: Text to speak
        """
        if not self.tts_enabled:
            logger.info("TTS disabled, skipping speech synthesis")
            return

        if self._tts is None:
            logger.warning("TTS not available")
            return

        # Retry logic for TTS (handles connection warm-up issues)
        max_retries = 2
        for attempt in range(max_retries):
            try:
                logger.info(f"TTS: Attempting to synthesize: {text[:50]}...")
                result = await self._tts.synthesize(text)
                if result:
                    sample_rate, audio_data = result
                    logger.info(f"TTS: Got audio: {audio_data.shape}, {sample_rate}Hz, putting in output_queue")

                    # Feed to head wobbler for expressive movement
                    if self.deps.head_wobbler is not None:
                        # Convert to base64 for wobbler (it expects the same format as before)
                        audio_b64 = base64.b64encode(audio_data.tobytes()).decode("utf-8")
                        self.deps.head_wobbler.feed(audio_b64)

                    # Calculate playback duration and schedule face tracking re-enable
                    audio_duration = len(audio_data) / sample_rate
                    # Add a small buffer (0.5s) to ensure playback completes
                    re_enable_delay = audio_duration + 0.5

                    # Disable face tracking during playback
                    async with self._audio_playback_lock:
                        self._is_playing_audio = True
                        if self.deps.camera_worker and self.deps.camera_worker.head_tracker:
                            # Save user's current preference (not just current state)
                            was_enabled_by_user = self._user_face_tracking_preference
                            self.deps.camera_worker.set_head_tracking_enabled(False)
                            logger.debug(f"Face tracking disabled during TTS playback (will re-enable in {re_enable_delay:.1f}s if user preference is enabled)")

                            # Schedule re-enabling face tracking after playback
                            # Only re-enable if user has it enabled in their preferences
                            if was_enabled_by_user:
                                asyncio.create_task(self._re_enable_face_tracking_after_delay(
                                    re_enable_delay
                                ))

                    # Queue audio for playback
                    await self.output_queue.put((sample_rate, audio_data))
                    logger.info(f"TTS: Audio successfully queued, queue size: {self.output_queue.qsize()}")
                    return  # Success, exit retry loop
                else:
                    logger.warning(f"TTS returned no audio (attempt {attempt + 1}/{max_retries})")
                    if attempt < max_retries - 1:
                        logger.info("Retrying TTS synthesis...")
                        await asyncio.sleep(0.5)  # Brief delay before retry
            except Exception as e:
                logger.error(f"TTS error on attempt {attempt + 1}/{max_retries}: {e}")
                if attempt < max_retries - 1:
                    logger.info("Retrying TTS synthesis...")
                    await asyncio.sleep(0.5)  # Brief delay before retry
                else:
                    # Last attempt failed, give up
                    logger.error("TTS synthesis failed after all retries")
                    raise

    async def _re_enable_face_tracking_after_delay(self, delay: float) -> None:
        """Re-enable face tracking after a delay if user prefers it enabled.

        Args:
            delay: Delay in seconds before re-enabling
        """
        try:
            await asyncio.sleep(delay)
            async with self._audio_playback_lock:
                # Only re-enable if user prefers it enabled
                if self._user_face_tracking_preference and self.deps.camera_worker:
                    self._is_playing_audio = False
                    if self.deps.camera_worker.head_tracker:
                        self.deps.camera_worker.set_head_tracking_enabled(True)
                        logger.debug("Face tracking re-enabled after TTS playback completed")
                else:
                    # Clear the playing audio state even if we don't re-enable tracking
                    self._is_playing_audio = False
                    logger.debug("TTS playback completed, face tracking remains disabled per user preference")
        except Exception as e:
            logger.warning(f"Error re-enabling face tracking: {e}")

    def _parse_speech_text(self, response_text: str) -> str:
        """Parse speech content from LLM response.
        
        Removes expression tags like [开心地眨眨眼] and returns only
        the text that should be spoken.
        
        Args:
            response_text: Full response text from LLM
            
        Returns:
            Text content without expression tags
        """
        import re
        
        # Remove expression tags like [xxx]
        text = re.sub(r'\[[^\]]+\]', '', response_text)
        
        # Remove multiple blank lines and trim
        lines = [line.strip() for line in text.split('\n') if line.strip()]
        text = ' '.join(lines)
        
        # Remove asterisk-enclosed actions like *xxx*
        text = re.sub(r'\*[^*]+\*', '', text)
        
        # Clean up extra spaces
        text = re.sub(r'\s+', ' ', text).strip()
        
        if not text:
            # If nothing left after parsing, return original
            return response_text
            
        return text
    
    def _build_tools(self) -> list[dict]:
        """Build the tool list for LLM."""
        return get_tool_specs()
    
    async def receive(self, frame: Tuple[int, NDArray]) -> None:
        """Receive audio from the robot microphone.
        
        This implements speech detection and buffering.
        """
        input_sr, audio = frame
        
        # Handle stereo to mono conversion
        if audio.ndim == 2:
            if audio.shape[1] > audio.shape[0]:
                audio = audio.T
            if audio.shape[1] > 1:
                audio = audio[:, 0]
        
        audio = audio.flatten()
        
        # Convert to float for processing
        if audio.dtype == np.int16:
            audio_float = audio.astype(np.float32) / 32768.0
        else:
            audio_float = audio.astype(np.float32)
        
        # Resample to target sample rate
        if input_sr != SAMPLE_RATE:
            num_samples = int(len(audio_float) * SAMPLE_RATE / input_sr)
            audio_float = resample(audio_float, num_samples).astype(np.float32)
            audio = (audio_float * 32767).astype(np.int16)
        
        # Speech detection
        is_speaking, state_changed = self._speech_detector.process(audio)

        # 流式 ASR 处理
        if state_changed:
            if is_speaking:
                # === 语音开始 ===
                logger.info("Speech started, starting streaming ASR...")
                self.deps.movement_manager.set_listening(True)

                # 清空之前的输出队列
                while not self.output_queue.empty():
                    try:
                        self.output_queue.get_nowait()
                    except asyncio.QueueEmpty:
                        break

                # 启动流式 ASR (仅 Volcengine 支持)
                if self._asr_provider == "volcengine":
                    await self._start_streaming_asr()
            else:
                # === 语音结束 ===
                logger.info("Speech ended, stopping streaming ASR...")
                self.deps.movement_manager.set_listening(False)

                # 停止流式 ASR 并获取最终结果
                if self._streaming_asr is not None:
                    asyncio.create_task(self._stop_streaming_asr())
                else:
                    # 降级处理：使用原来的批量 ASR
                    if self._audio_buffer:
                        combined_audio = np.concatenate(self._audio_buffer)
                        self._audio_buffer.clear()
                        asyncio.create_task(self._process_speech(combined_audio))

        # 语音进行中：发送音频到流式 ASR
        if is_speaking and self._streaming_asr is not None:
            # 转换为 16kHz (ASR 需要)
            audio_16k = self._convert_to_16k(audio, SAMPLE_RATE)
            await self._streaming_asr.send_audio(audio_16k)

        # 继续缓冲音频 (保留用于批量 ASR 降级)
        if is_speaking:
            self._audio_buffer.append(audio)
    
    async def emit(self) -> Tuple[int, NDArray[np.int16]] | AdditionalOutputs | None:
        """Get the next output (audio or transcript)."""
        return await wait_for_item(self.output_queue)
    
    async def inject_command(self, command: str) -> str:
        """Inject a text command as if user said it.
        
        Args:
            command: The command text to process
            
        Returns:
            Response from the assistant
        """
        if self._llm is None:
            return "LLM 未初始化"
            
        logger.info("Injected command: %s", command)
        
        try:
            # Get LLM response
            tools = self._build_tools()
            response_text, tool_call = await self._llm.chat(command, tools)
            
            # Handle tool calls if any
            while tool_call:
                tool_name = tool_call["name"]
                tool_args = tool_call["arguments"]
                logger.info("Tool call: %s(%s)", tool_name, tool_args[:50] if len(tool_args) > 50 else tool_args)
                
                # Execute tool
                result = await dispatch_tool_call(tool_name, tool_args, self.deps)
                logger.debug("Tool result: %s", str(result)[:100])
                
                # Get next response
                response_text, tool_call = await self._llm.continue_with_tool_result(
                    tool_name, tool_args, result
                )
            
            if not response_text:
                response_text = "我理解了。"
            
            logger.info("Assistant: %s", response_text[:100] if len(response_text) > 100 else response_text)
            
            # Speak the response if TTS enabled
            speech_text = self._parse_speech_text(response_text)
            await self._speak(speech_text)
            
            return response_text
            
        except Exception as e:
            logger.error("Error processing command: %s", e)
            return f"处理命令时出错: {str(e)}"
    
    def set_asr_enabled(self, enabled: bool) -> None:
        """Enable or disable ASR."""
        self.asr_enabled = enabled
        logger.info("ASR %s", "enabled" if enabled else "disabled")
    
    def set_tts_enabled(self, enabled: bool) -> None:
        """Enable or disable TTS."""
        self.tts_enabled = enabled
        logger.info("TTS %s", "enabled" if enabled else "disabled")

    def set_face_tracking_enabled(self, enabled: bool) -> None:
        """Enable or disable face tracking (user preference).

        This sets the user's preferred face tracking state, which will be
        respected even after TTS playback temporarily disables tracking.

        Args:
            enabled: Whether face tracking should be enabled
        """
        self._user_face_tracking_preference = enabled

        if not self.deps.camera_worker:
            logger.warning("Cannot set face tracking: camera_worker not available")
            return

        # If enabling and no head_tracker exists, create one dynamically
        if enabled and not self.deps.camera_worker.head_tracker:
            logger.info("Creating head tracker dynamically...")
            try:
                from reachy_mini_openclaw.config import config
                tracker_type = config.HEAD_TRACKER_TYPE or "yolo"

                if tracker_type == "yolo":
                    from reachy_mini_openclaw.vision.yolo_head_tracker import HeadTracker
                    tracker = HeadTracker(device="cpu")
                else:
                    from reachy_mini_openclaw.vision.mediapipe_tracker import HeadTracker
                    tracker = HeadTracker()

                self.deps.camera_worker.head_tracker = tracker
                logger.info(f"{tracker_type} head tracker created successfully")
            except Exception as e:
                logger.error(f"Failed to create head tracker: {e}")
                return

        self.deps.camera_worker.set_head_tracking_enabled(enabled)
        logger.info("Face tracking %s", "enabled" if enabled else "disabled")

    async def switch_tts_provider(self, provider: str) -> Tuple[bool, str]:
        """Switch TTS provider between 'volcengine' and 'edge'.

        Args:
            provider: TTS provider to switch to ('volcengine' or 'edge')

        Returns:
            Tuple of (success, message)
        """
        if provider not in ("volcengine", "edge"):
            return False, f"❌ 无效的 TTS 提供商: {provider}"

        logger.info(f"Switching TTS provider to: {provider}")

        # Initialize new TTS provider
        new_tts = None
        if provider == "volcengine":
            if config.VOLCENGINE_TTS_APP_ID and config.VOLCENGINE_TTS_ACCESS_TOKEN:
                try:
                    new_tts = VolcengineTTSAdapter(enable_emotion=True)
                    logger.info("Initialized Volcengine TTS with emotion support")
                    # Test synthesis
                    test_audio = await new_tts.synthesize("测试")
                    if test_audio:
                        logger.info("Volcengine TTS test successful")
                    else:
                        logger.warning("Volcengine TTS test returned no audio")
                except Exception as e:
                    logger.error(f"Volcengine TTS initialization failed: {e}")
                    return False, f"❌ 火山引擎 TTS 初始化失败: {e}"
            else:
                return False, "❌ 火山引擎 TTS 凭证未配置，请在 .env 中设置 VOLCENGINE_TTS_APP_ID 和 VOLCENGINE_TTS_ACCESS_TOKEN"

        elif provider == "edge":
            try:
                new_tts = EdgeTTS(voice="zh-CN-XiaoxiaoNeural")
                logger.info("Initialized Edge TTS")
                # Test synthesis
                test_audio = await new_tts.synthesize("测试")
                if test_audio:
                    logger.info("Edge TTS test successful")
                else:
                    logger.warning("Edge TTS test returned no audio")
            except Exception as e:
                logger.error(f"Edge TTS initialization failed: {e}")
                return False, f"❌ Edge TTS 初始化失败: {e}"

        if new_tts is None:
            return False, f"❌ TTS 提供商 {provider} 初始化失败"

        # Switch to new TTS
        self._tts = new_tts

        # Update config and .env file
        import os
        from pathlib import Path
        config.TTS_PROVIDER = provider
        os.environ["TTS_PROVIDER"] = provider

        # Update .env file
        project_root = Path(__file__).parent.parent.parent
        env_file = project_root / ".env"
        if env_file.exists():
            try:
                with open(env_file, 'r', encoding='utf-8') as f:
                    lines = f.readlines()

                # Update or add TTS_PROVIDER line
                updated = False
                for i, line in enumerate(lines):
                    if line.startswith("TTS_PROVIDER="):
                        lines[i] = f"TTS_PROVIDER={provider}\n"
                        updated = True
                        break

                if not updated:
                    # Add TTS_PROVIDER after LLM_PROVIDER line
                    for i, line in enumerate(lines):
                        if line.startswith("LLM_PROVIDER="):
                            lines.insert(i + 1, f"TTS_PROVIDER={provider}\n")
                            break
                    else:
                        # Add to end
                        lines.append(f"\nTTS_PROVIDER={provider}\n")

                with open(env_file, 'w', encoding='utf-8') as f:
                    f.writelines(lines)

                logger.info(f"Updated .env file with TTS_PROVIDER={provider}")
            except Exception as e:
                logger.warning(f"Failed to update .env file: {e}")

        tts_name = "火山引擎 TTS" if provider == "volcengine" else "Edge TTS"
        return True, f"✅ 已切换到 {tts_name}"

    async def switch_asr_provider(self, provider: str) -> Tuple[bool, str]:
        """Switch ASR provider between 'volcengine' and 'whisper'.

        Args:
            provider: ASR provider to switch to ('volcengine' or 'whisper')

        Returns:
            Tuple of (success, message)
        """
        if provider not in ("volcengine", "whisper"):
            return False, f"❌ 无效的 ASR 提供商: {provider}"

        if provider == self._asr_provider:
            return True, f"ℹ️ 已经是 {provider} ASR"

        logger.info(f"Switching ASR provider to: {provider}")

        # Initialize new ASR provider
        new_asr = None
        if provider == "whisper":
            try:
                new_asr = WhisperASRSession(
                    model_size=config.WHISPER_MODEL,
                    device=config.WHISPER_DEVICE,
                    compute_type=config.WHISPER_COMPUTE_TYPE,
                )
                logger.info(f"Initialized Whisper ASR ({config.WHISPER_MODEL}) on {config.WHISPER_DEVICE}")
            except Exception as e:
                logger.error(f"Whisper ASR initialization failed: {e}")
                return False, f"❌ Whisper ASR 初始化失败: {e}"

        elif provider == "volcengine":
            if config.VOLCENGINE_ASR_APP_ID and config.VOLCENGINE_ASR_ACCESS_KEY:
                try:
                    new_asr = VolcengineASRSession()
                    logger.info("Initialized Volcengine ASR")
                except Exception as e:
                    logger.error(f"Volcengine ASR initialization failed: {e}")
                    return False, f"❌ 火山引擎 ASR 初始化失败: {e}"
            else:
                return False, "❌ 火山引擎 ASR 凭证未配置，请在 .env 中设置 VOLCENGINE_ASR_APP_ID 和 VOLCENGINE_ASR_ACCESS_KEY"

        if new_asr is None:
            return False, f"❌ ASR 提供商 {provider} 初始化失败"

        # Switch to new ASR
        self._asr = new_asr
        self._asr_provider = provider

        # Update config and .env file
        import os
        from pathlib import Path
        config.ASR_PROVIDER = provider
        os.environ["ASR_PROVIDER"] = provider

        # Update .env file
        project_root = Path(__file__).parent.parent.parent
        env_file = project_root / ".env"
        if env_file.exists():
            try:
                with open(env_file, 'r', encoding='utf-8') as f:
                    lines = f.readlines()

                # Update or add ASR_PROVIDER line
                updated = False
                for i, line in enumerate(lines):
                    if line.startswith("ASR_PROVIDER="):
                        lines[i] = f"ASR_PROVIDER={provider}\n"
                        updated = True
                        break

                if not updated:
                    # Add ASR_PROVIDER after LLM_PROVIDER line
                    for i, line in enumerate(lines):
                        if line.startswith("LLM_PROVIDER="):
                            lines.insert(i + 1, f"ASR_PROVIDER={provider}\n")
                            break
                    else:
                        # Add to end
                        lines.append(f"\nASR_PROVIDER={provider}\n")

                with open(env_file, 'w', encoding='utf-8') as f:
                    f.writelines(lines)

                logger.info(f"Updated .env file with ASR_PROVIDER={provider}")
            except Exception as e:
                logger.warning(f"Failed to update .env file: {e}")

        asr_name = "火山引擎 ASR" if provider == "volcengine" else f"Whisper ASR ({config.WHISPER_MODEL})"
        return True, f"✅ 已切换到 {asr_name}"

    async def shutdown(self) -> None:
        """Shutdown the handler."""
        logger.info("Shutting down Voice Handler...")
        self._stop_event.set()

        # 停止流式 ASR
        if self._streaming_asr is not None:
            await self._stop_streaming_asr()

        # ASR session is self-managed, no need to close

        # Stop movement system
        if self.deps.head_wobbler:
            self.deps.head_wobbler.stop()
        if self.deps.movement_manager:
            self.deps.movement_manager.stop()

        # Clear queue
        while not self.output_queue.empty():
            try:
                self.output_queue.get_nowait()
            except asyncio.QueueEmpty:
                break

        logger.info("Voice Handler stopped")
