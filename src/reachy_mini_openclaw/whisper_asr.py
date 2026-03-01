"""Local Whisper ASR using Faster Whisper.

This module provides local speech recognition using Faster Whisper,
which is much faster than the original OpenAI Whisper implementation.
"""

import asyncio
import logging
import queue
import threading
import time
from typing import Optional, Tuple

import numpy as np
from numpy.typing import NDArray

from reachy_mini_openclaw.config import config

logger = logging.getLogger(__name__)


class WhisperASRSession:
    """Local Whisper ASR session using Faster Whisper.

    This provides local speech recognition without requiring cloud APIs.
    """

    def __init__(
        self,
        model_size: str = "base",
        device: str = "cuda",
        compute_type: str = "float16",
        sample_rate: int = 16000,
    ):
        """Initialize the Whisper ASR session.

        Args:
            model_size: Model size (tiny, base, small, medium, large)
            device: Device to use (cuda, cpu, auto)
            compute_type: Compute type (float16, int8, etc.)
            sample_rate: Audio sample rate (Whisper requires 16kHz)
        """
        from faster_whisper import WhisperModel

        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self.sample_rate = sample_rate

        # Show device info
        device_info = device
        if device == "cuda":
            try:
                import torch
                if torch.cuda.is_available():
                    gpu_name = torch.cuda.get_device_name(0)
                    device_info = f"CUDA ({gpu_name})"
                    logger.info(f"✅ GPU detected: {gpu_name}")
                else:
                    logger.warning("⚠️ CUDA requested but not available, falling back to CPU")
                    device = "cpu"
                    device_info = "CPU (fallback)"
            except ImportError:
                logger.warning("⚠️ PyTorch not available, cannot check GPU")
                device_info = device

        logger.info(f"📥 Loading Whisper model: {model_size} on {device_info} ({compute_type})...")
        logger.info(f"   Model will be downloaded from HuggingFace on first use (~140MB for base)")
        start_time = time.time()

        self.model = WhisperModel(
            model_size,
            device=device,
            compute_type=compute_type,
            download_root=None,  # Use default cache location
        )

        load_time = time.time() - start_time
        logger.info(f"✅ Whisper model loaded in {load_time:.2f}s")

        # Audio buffer
        self._audio_buffer: list[NDArray] = []
        self._buffer_lock = threading.Lock()

        # Detection state
        self._is_speech_detected = False
        self._silence_start = None
        self._speech_start = None

        # Speech detection parameters
        self._speech_threshold = 0.02  # RMS energy threshold
        self._min_speech_duration = 0.3  # Minimum speech duration (seconds)
        self._silence_duration = 0.8  # Silence duration to end speech (seconds)
        self._min_audio_length = 0.5  # Minimum audio length for transcription (seconds)

        # Result queue
        self._result_queue: asyncio.Queue[Optional[str]] = asyncio.Queue()

    def add_audio(self, audio: NDArray) -> None:
        """Add audio chunk to buffer.

        Args:
            audio: Audio chunk (should be 16kHz mono)
        """
        with self._buffer_lock:
            self._audio_buffer.append(audio)

    def _detect_speech(self) -> Optional[NDArray]:
        """Detect speech in audio buffer.

        Returns:
            Audio array with speech, or None if no complete speech detected
        """
        with self._buffer_lock:
            if not self._audio_buffer:
                return None

            # Combine all buffered audio
            combined = np.concatenate(self._audio_buffer)
            self._audio_buffer.clear()

            # Calculate RMS energy
            if combined.dtype == np.int16:
                audio_float = combined.astype(np.float32) / 32768.0
            else:
                audio_float = combined

            rms = np.sqrt(np.mean(audio_float ** 2))

            # Check if speech detected
            is_speech = rms > self._speech_threshold

            if is_speech and not self._is_speech_detected:
                # Speech started
                self._is_speech_detected = True
                self._speech_start = time.time()
                self._silence_start = None
                logger.debug(f"Speech detected (RMS: {rms:.4f})")

            elif not is_speech and self._is_speech_detected:
                # Silence during speech
                if self._silence_start is None:
                    self._silence_start = time.time()
                else:
                    silence_duration = time.time() - self._silence_start
                    if silence_duration >= self._silence_duration:
                        # Speech ended
                        self._is_speech_detected = False
                        speech_duration = time.time() - self._speech_start

                        # Only process if speech was long enough
                        if speech_duration >= self._min_speech_duration:
                            audio_duration = len(combined) / self.sample_rate
                            if audio_duration >= self._min_audio_length:
                                logger.info(f"Speech ended: {speech_duration:.2f}s, audio: {audio_duration:.2f}s")
                                return combined

                        # Reset
                        self._speech_start = None
                        self._silence_start = None

            return None

    async def transcribe(self, audio: NDArray) -> str:
        """Transcribe audio to text.

        Args:
            audio: Audio data (any sample rate, will be resampled to 16kHz)

        Returns:
            Transcribed text, or empty string if transcription failed
        """
        try:
            # Convert audio to float32 if needed
            if audio.dtype == np.int16:
                audio_float = audio.astype(np.float32) / 32768.0
            else:
                audio_float = audio

            # Flatten if needed
            if audio_float.ndim > 1:
                audio_float = audio_float.flatten()

            # Resample to 16kHz if needed (Whisper requires 16kHz)
            from scipy.signal import resample
            input_sr = 24000  # VoiceHandler uses 24kHz
            target_sr = 16000  # Whisper requires 16kHz

            if len(audio_float) / input_sr != len(audio_float) / target_sr:
                # Calculate new number of samples
                num_samples = int(len(audio_float) * target_sr / input_sr)
                audio_float = resample(audio_float, num_samples)
                # resample returns float64, clip and convert back to float32
                audio_float = np.clip(audio_float, -1.0, 1.0).astype(np.float32)
                logger.debug(f"Resampled audio: {input_sr}Hz -> {target_sr}Hz")

            duration = len(audio_float) / target_sr
            logger.info(f"🎙️  Whisper transcribing {len(audio_float)} samples ({duration:.2f}s)...")

            # Transcribe with progress indication
            import time
            start_time = time.time()

            segments, info = self.model.transcribe(
                audio_float,
                language="zh",  # Chinese by default
                beam_size=5,
                vad_filter=True,
                vad_parameters={
                    "min_silence_duration_ms": 500,
                    "speech_pad_ms": 30,
                },
            )

            # Combine all segments
            transcription = " ".join([segment.text.strip() for segment in segments])

            elapsed = time.time() - start_time
            logger.info(f"⏱️  Whisper inference took {elapsed:.2f}s (realtime = {elapsed/duration:.2f}x)")

            if transcription:
                # Remove language prefix if present
                if transcription.startswith("zh:") or transcription.startswith("ZH:"):
                    transcription = transcription[3:].strip()

                logger.info(f"✅ Whisper result: {transcription}")
                logger.debug(f"   Language: {info.language} (probability: {info.language_probability:.2f})")
                if self.device == "cuda":
                    logger.info(f"   🔥 Using GPU acceleration")
                return transcription
            else:
                logger.warning("⚠️ Whisper transcription returned empty result")
                return ""

        except Exception as e:
            logger.error(f"❌ Whisper transcription error: {e}", exc_info=True)
            return ""

    def process_audio(self, audio: NDArray) -> None:
        """Process audio chunk (synchronous, for streaming).

        Args:
            audio: Audio chunk
        """
        self.add_audio(audio)
        speech_audio = self._detect_speech()
        if speech_audio is not None:
            # Put result in queue (will be processed asynchronously)
            asyncio.create_task(self._process_speech(speech_audio))

    async def _process_speech(self, audio: NDArray) -> None:
        """Process detected speech asynchronously.

        Args:
            audio: Speech audio
        """
        text = await self.transcribe(audio)
        await self._result_queue.put(text)

    async def get_transcription(self) -> Optional[str]:
        """Get next transcription result.

        Returns:
            Transcribed text, or None if no transcription available
        """
        try:
            return await asyncio.wait_for(self._result_queue.get(), timeout=0.1)
        except asyncio.TimeoutError:
            return None

    def reset(self) -> None:
        """Reset the ASR session state."""
        with self._buffer_lock:
            self._audio_buffer.clear()
        self._is_speech_detected = False
        self._silence_start = None
        self._speech_start = None

        # Clear result queue
        while not self._result_queue.empty():
            try:
                self._result_queue.get_nowait()
            except asyncio.QueueEmpty:
                break

    def close(self) -> None:
        """Close the ASR session and release resources."""
        logger.info("Closing Whisper ASR session")
        self.reset()
        # Faster Whisper model doesn't need explicit cleanup
