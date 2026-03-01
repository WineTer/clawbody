"""TTS adapter for VoiceHandler integration.

This module provides a compatible interface for VolcengineTTS
to work with the existing VoiceHandler architecture.
"""

import logging
from typing import Optional, Tuple

import numpy as np
from numpy.typing import NDArray

from .volcengine_tts import VolcengineTTS
from .emotion_tts import EmotionTTSService
from ..emotion.emotions import Emotion

logger = logging.getLogger(__name__)

# Sample rate for audio output
SAMPLE_RATE = 24000


class VolcengineTTSAdapter:
    """Adapter for Volcengine TTS to integrate with VoiceHandler.

    This class wraps VolcengineTTS/EmotionTTSService and provides
    a compatible interface with EdgeTTS/OpenAITTS.
    """

    def __init__(
        self,
        enable_emotion: bool = True,
        voice_type: Optional[str] = None,
    ):
        """Initialize the TTS adapter.

        Args:
            enable_emotion: Whether to enable emotion-aware TTS
            voice_type: Voice type (uses config default if None)
        """
        from ..config import config

        self.enable_emotion = enable_emotion
        self.voice_type = voice_type or config.VOLCENGINE_TTS_VOICE_TYPE

        if enable_emotion:
            self.tts_service = EmotionTTSService(voice_type=self.voice_type)
            logger.info(f"VolcengineTTSAdapter initialized with emotion support, voice: {self.voice_type}")
        else:
            self.tts_service = VolcengineTTS(voice_type=self.voice_type)
            logger.info(f"VolcengineTTSAdapter initialized without emotion support, voice: {self.voice_type}")

    def set_voice_type(self, voice_type: str):
        """Change the voice type for TTS.

        Args:
            voice_type: New voice type to use
        """
        if self.enable_emotion and hasattr(self.tts_service, 'set_voice_type'):
            self.tts_service.set_voice_type(voice_type)
        elif hasattr(self.tts_service, 'set_voice_type'):
            self.tts_service.set_voice_type(voice_type)
        else:
            logger.warning("set_voice_type not supported by current TTS service")

    async def synthesize(
        self,
        text: str,
        emotion: Optional[Emotion] = None
    ) -> Optional[Tuple[int, NDArray]]:
        """Synthesize text to audio.

        Args:
            text: Text to synthesize
            emotion: Optional emotion to use (only works if enable_emotion=True)

        Returns:
            Tuple of (sample_rate, audio_data) or None if failed
        """
        try:
            if self.enable_emotion:
                # Use emotion-aware TTS
                if emotion:
                    audio_data = await self.tts_service.synthesize_with_emotion(
                        text=text,
                        emotion=emotion,
                        auto_detect=False
                    )
                else:
                    audio_data = await self.tts_service.synthesize_with_emotion(
                        text=text,
                        auto_detect=True
                    )
            else:
                # Use plain TTS
                audio_data = await self.tts_service.synthesize(text=text)

            if not audio_data:
                logger.warning("TTS returned empty audio data")
                return None

            # Convert bytes to numpy array
            # Volcengine TTS returns PCM 24kHz, 16-bit, mono
            audio_array = np.frombuffer(audio_data, dtype=np.int16)

            # Log raw audio statistics for debugging
            raw_min = audio_array.min() if len(audio_array) > 0 else 0
            raw_max = audio_array.max() if len(audio_array) > 0 else 0
            raw_mean = audio_array.mean() if len(audio_array) > 0 else 0
            logger.info(f"[TTS-{self.voice_type[:20]}] {len(audio_array)} samples, "
                       f"raw: min={raw_min}, max={raw_max}, mean={raw_mean:.2f}")

            # Resample to 16kHz if needed (Reachy Mini requires 16kHz)
            from scipy.signal import resample
            target_sr = 16000
            if SAMPLE_RATE != target_sr:
                logger.info(f"[TTS-{self.voice_type[:20]}] Resampling: {SAMPLE_RATE}Hz -> {target_sr}Hz")
                # Use same method as reachy_mini_conversation_app
                num_samples = int(len(audio_array) * target_sr / SAMPLE_RATE)
                audio_array = resample(audio_array, num_samples)
                # resample returns float64, clip and convert back to int16
                audio_array = np.clip(audio_array, -32768, 32767).astype(np.int16)

                # Log resampled statistics
                logger.info(f"[TTS-{self.voice_type[:20]}] After resample: min={audio_array.min()}, max={audio_array.max()}")

            return (target_sr, audio_array.reshape(1, -1))

        except Exception as e:
            logger.error(f"TTS synthesis error: {e}")
            return None

    async def synthesize_stream(
        self,
        text: str,
        emotion: Optional[Emotion] = None
    ):
        """Stream synthesize text to audio.

        Args:
            text: Text to synthesize
            emotion: Optional emotion to use

        Yields:
            Audio chunks as (sample_rate, audio_data) tuples
        """
        try:
            if self.enable_emotion:
                if emotion:
                    stream_gen = self.tts_service.synthesize_stream_with_emotion(
                        text=text,
                        emotion=emotion,
                        auto_detect=False
                    )
                else:
                    stream_gen = self.tts_service.synthesize_stream_with_emotion(
                        text=text,
                        auto_detect=True
                    )
            else:
                stream_gen = self.tts_client.synthesize_stream(text=text)

            async for chunk in stream_gen:
                if chunk:
                    audio_array = np.frombuffer(chunk, dtype=np.int16)
                    yield (SAMPLE_RATE, audio_array.reshape(1, -1))

        except Exception as e:
            logger.error(f"TTS streaming error: {e}")

    def detect_emotion(self, text: str) -> Optional[Emotion]:
        """Detect emotion from text.

        Args:
            text: Input text

        Returns:
            Detected emotion or None if emotion detection disabled
        """
        if self.enable_emotion and hasattr(self.tts_service, 'detect_emotion'):
            return self.tts_service.detect_emotion(text)
        return None
