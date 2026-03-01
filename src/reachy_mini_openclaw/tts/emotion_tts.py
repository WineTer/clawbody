"""Emotion-aware TTS service.

This module combines emotion recognition with TTS for expressive speech.
"""

import logging
from typing import AsyncGenerator, Optional

from ..emotion.emotions import Emotion, EmotionParams, get_emotion_params
from ..emotion.recognizer import EmotionRecognizer
from .volcengine_tts import VolcengineTTS

logger = logging.getLogger(__name__)


class EmotionTTSService:
    """Emotion-aware text-to-speech service.

    This service:
    1. Recognizes emotion from text (if not specified)
    2. Maps emotion to voice parameters
    3. Synthesizes speech with appropriate parameters
    """

    def __init__(
        self,
        tts_client: Optional[VolcengineTTS] = None,
        emotion_recognizer: Optional[EmotionRecognizer] = None,
        voice_type: Optional[str] = None
    ):
        """Initialize the emotion TTS service.

        Args:
            tts_client: TTS client (creates default if None)
            emotion_recognizer: Emotion recognizer (creates default if None)
            voice_type: Voice type to use (uses config default if None)
        """
        from ..config import config

        # Use provided voice_type or fall back to config
        final_voice_type = voice_type or config.VOLCENGINE_TTS_VOICE_TYPE

        if tts_client:
            self.tts_client = tts_client
        else:
            self.tts_client = VolcengineTTS(voice_type=final_voice_type)

        self.recognizer = emotion_recognizer or EmotionRecognizer()
        logger.info(f"EmotionTTSService initialized with voice: {final_voice_type}")

    def set_voice_type(self, voice_type: str):
        """Change the voice type for TTS.

        Args:
            voice_type: New voice type to use
        """
        self.tts_client.set_voice_type(voice_type)
        logger.info(f"EmotionTTSService voice type changed to: {voice_type}")

    async def synthesize_with_emotion(
        self,
        text: str,
        emotion: Optional[Emotion] = None,
        auto_detect: bool = True
    ) -> bytes:
        """Synthesize speech with emotion (non-streaming).

        Args:
            text: Text to synthesize
            emotion: Specific emotion to use (None for auto-detect)
            auto_detect: Whether to auto-detect emotion from text

        Returns:
            Complete audio data
        """
        # Detect emotion if not specified
        if emotion is None and auto_detect:
            emotion, confidence = self.recognizer.recognize(text)
            logger.debug(f"Auto-detected emotion: {emotion.value} (confidence: {confidence:.2f})")
        elif emotion is None:
            emotion = Emotion.NEUTRAL

        # Get emotion parameters
        params = get_emotion_params(emotion)

        logger.info(f"Synthesizing with emotion: {emotion.value}, speed={params.speed}, volume={params.volume}")

        # Synthesize with parameters
        return await self.tts_client.synthesize(
            text=text,
            speed=params.speed,
            volume=params.volume
        )

    async def synthesize_stream_with_emotion(
        self,
        text: str,
        emotion: Optional[Emotion] = None,
        auto_detect: bool = True
    ) -> AsyncGenerator[bytes, None]:
        """Synthesize speech with emotion (streaming).

        Args:
            text: Text to synthesize
            emotion: Specific emotion to use (None for auto-detect)
            auto_detect: Whether to auto-detect emotion from text

        Yields:
            Audio chunks
        """
        # Detect emotion if not specified
        if emotion is None and auto_detect:
            emotion, confidence = self.recognizer.recognize(text)
            logger.debug(f"Auto-detected emotion: {emotion.value} (confidence: {confidence:.2f})")
        elif emotion is None:
            emotion = Emotion.NEUTRAL

        # Get emotion parameters
        params = get_emotion_params(emotion)

        logger.info(f"Streaming synthesis with emotion: {emotion.value}, speed={params.speed}, volume={params.volume}")

        # Stream with parameters
        async for chunk in self.tts_client.synthesize_stream(
            text=text,
            speed=params.speed,
            volume=params.volume
        ):
            yield chunk

    def detect_emotion(self, text: str) -> Emotion:
        """Detect emotion from text.

        Args:
            text: Input text

        Returns:
            Detected emotion
        """
        emotion, _ = self.recognizer.recognize(text)
        return emotion


# Singleton instance
_emotion_tts_instance = None


def get_emotion_tts_service() -> EmotionTTSService:
    """Get the singleton emotion TTS service instance."""
    global _emotion_tts_instance
    if _emotion_tts_instance is None:
        _emotion_tts_instance = EmotionTTSService()
    return _emotion_tts_instance
