"""Emotion system for Reachy Pine.

This module provides emotion recognition and expression capabilities.
"""

from .emotions import Emotion, EmotionParams, get_emotion_params, EMOTION_PRESETS, EMOTION_DESCRIPTIONS
from .recognizer import EmotionRecognizer, get_emotion_recognizer

__all__ = [
    'Emotion',
    'EmotionParams',
    'get_emotion_params',
    'EMOTION_PRESETS',
    'EMOTION_DESCRIPTIONS',
    'EmotionRecognizer',
    'get_emotion_recognizer',
]
