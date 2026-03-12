"""Emotion definitions and parameters for Reachy Pine.

This module defines emotions and their corresponding voice parameters.
"""

from dataclasses import dataclass
from enum import Enum
from typing import List


class Emotion(Enum):
    """Emotion types for expressive speech.

    Each emotion maps to specific TTS parameters (speed, volume, pitch).
    """
    NEUTRAL = "neutral"       # 中性
    HAPPY = "happy"           # 开心
    SAD = "sad"               # 悲伤
    ANGRY = "angry"           # 生气
    GENTLE = "gentle"         # 温柔
    SERIOUS = "serious"       # 严肃
    EXCITED = "excited"       # 兴奋
    APOLOGETIC = "apologetic" # 歉意
    CURIOUS = "curious"       # 好奇
    SURPRISED = "surprised"   # 惊讶


@dataclass
class EmotionParams:
    """Voice parameters for an emotion.

    Attributes:
        emotion: The emotion type
        speed: Speech speed ratio (0.5-2.0, 1.0 = normal)
        volume: Volume ratio (0.5-2.0, 1.0 = normal)
        pitch: Pitch adjustment in semitones (-12 to +12, 0 = normal)
        intensity: Emotion intensity (0.0-1.0)
        breathiness: Breathing sound amount (0.0-1.0)
        emphasis_words: Words to emphasize
    """
    emotion: Emotion = Emotion.NEUTRAL
    speed: float = 1.0
    volume: float = 1.0
    pitch: float = 0.0
    intensity: float = 0.5
    breathiness: float = 0.0
    emphasis_words: List[str] = None

    def __post_init__(self):
        if self.emphasis_words is None:
            self.emphasis_words = []


# Emotion preset parameters
# These define how each emotion sounds in terms of voice parameters
EMOTION_PRESETS = {
    Emotion.NEUTRAL: EmotionParams(
        emotion=Emotion.NEUTRAL,
        speed=1.0,
        volume=1.0,
        pitch=0.0,
        intensity=0.5
    ),
    Emotion.HAPPY: EmotionParams(
        emotion=Emotion.HAPPY,
        speed=1.1,    # 稍快
        volume=1.1,   # 稍大声
        pitch=2.0,    # 音调上扬
        intensity=0.7
    ),
    Emotion.SAD: EmotionParams(
        emotion=Emotion.SAD,
        speed=0.9,    # 稍慢
        volume=0.9,   # 稍小声
        pitch=-2.0,   # 音调低沉
        intensity=0.6
    ),
    Emotion.ANGRY: EmotionParams(
        emotion=Emotion.ANGRY,
        speed=1.2,    # 较快
        volume=1.2,   # 较大声
        pitch=1.0,    # 稍微提高
        intensity=0.8
    ),
    Emotion.GENTLE: EmotionParams(
        emotion=Emotion.GENTLE,
        speed=0.95,   # 柔和
        volume=0.95,  # 温柔
        pitch=1.0,
        breathiness=0.3,  # 带气声
        intensity=0.5
    ),
    Emotion.SERIOUS: EmotionParams(
        emotion=Emotion.SERIOUS,
        speed=0.9,    # 稳重
        volume=1.0,
        pitch=-1.0,   # 稍低
        intensity=0.6
    ),
    Emotion.EXCITED: EmotionParams(
        emotion=Emotion.EXCITED,
        speed=1.3,    # 很快
        volume=1.15,  # 较大声
        pitch=3.0,    # 明显上扬
        intensity=0.9
    ),
    Emotion.APOLOGETIC: EmotionParams(
        emotion=Emotion.APOLOGETIC,
        speed=1.05,   # 稍快
        volume=0.9,   # 稍小声
        pitch=0.0,
        intensity=0.6
    ),
    Emotion.CURIOUS: EmotionParams(
        emotion=Emotion.CURIOUS,
        speed=1.0,
        volume=1.0,
        pitch=2.0,    # 音调上扬（疑问语气）
        intensity=0.5
    ),
    Emotion.SURPRISED: EmotionParams(
        emotion=Emotion.SURPRISED,
        speed=1.1,
        volume=1.1,
        pitch=4.0,    # 明显上扬
        intensity=0.7
    ),
}


def get_emotion_params(emotion: Emotion) -> EmotionParams:
    """Get emotion parameters for a given emotion.

    Args:
        emotion: The emotion type

    Returns:
        EmotionParams with preset values
    """
    return EMOTION_PRESETS.get(emotion, EMOTION_PRESETS[Emotion.NEUTRAL])


# Emotion descriptions for system prompts and UI
EMOTION_DESCRIPTIONS = {
    Emotion.NEUTRAL: "中性语气，平和自然",
    Emotion.HAPPY: "开心愉快，语气轻松上扬",
    Emotion.SAD: "悲伤低沉，语速缓慢",
    Emotion.ANGRY: "生气急促，音量较大",
    Emotion.GENTLE: "温柔亲切，带气声",
    Emotion.SERIOUS: "严肃认真，语速稳重",
    Emotion.EXCITED: "兴奋激动，语速快音调高",
    Emotion.APOLOGETIC: "歉意柔和，语速稍快",
    Emotion.CURIOUS: "好奇疑问，音调上扬",
    Emotion.SURPRISED: "惊讶意外，音调明显上扬",
}
