"""TTS system for Reachy Pine.

This module provides text-to-speech functionality using Volcengine (火山引擎).
"""

from .volcengine_tts import VolcengineTTS
from .emotion_tts import EmotionTTSService, get_emotion_tts_service
from .adapter import VolcengineTTSAdapter

__all__ = [
    'VolcengineTTS',
    'EmotionTTSService',
    'get_emotion_tts_service',
    'VolcengineTTSAdapter',
]
