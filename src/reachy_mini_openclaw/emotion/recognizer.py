"""Emotion recognition from text.

This module provides emotion recognition based on keywords and punctuation.
"""

import logging
from typing import Tuple

from .emotions import Emotion

logger = logging.getLogger(__name__)


class EmotionRecognizer:
    """Recognize emotions from text.

    Uses keyword matching and punctuation analysis to detect emotions.
    """

    # Emotion keyword mapping
    EMOTION_KEYWORDS = {
        Emotion.HAPPY: [
            "哈哈", "太好了", "太棒了", "开心", "高兴", "喜欢", "爱", "赞",
            "完美", "excellent", "great", "好耶", "耶", "嘻嘻", "😄", "😊",
            "不错", "厉害", "牛", "棒"
        ],
        Emotion.SAD: [
            "难过", "伤心", "遗憾", "可惜", "唉", "哎", "😢", "😭",
            "失望", "不好", "糟糕"
        ],
        Emotion.ANGRY: [
            "生气", "愤怒", "讨厌", "烦", "气死", "可恶", "😠", "😡",
            "滚", "烦人"
        ],
        Emotion.GENTLE: [
            "亲爱的", "宝贝", "温柔", "轻轻", "慢慢", "好的呢", "嗯嗯",
            "没关系", "别担心"
        ],
        Emotion.EXCITED: [
            "太厉害了", "惊喜", "激动", "兴奋", "wow", "哇", "天哪", "！！",
            "真的吗", "不敢相信"
        ],
        Emotion.APOLOGETIC: [
            "抱歉", "对不起", "不好意思", "sorry", "歉意", "失误", "我错了",
            "不好意思"
        ],
        Emotion.CURIOUS: [
            "为什么", "怎么", "什么", "？", "吗", "呢", "好奇",
            "想知道"
        ],
        Emotion.SURPRISED: [
            "真的吗", "不会吧", "居然", "竟然", "没想到", "原来", "哦",
            "天哪", "哇"
        ],
        Emotion.SERIOUS: [
            "注意", "重要", "必须", "一定", "严格", "认真", "请务必",
            "记住", "警告"
        ],
    }

    def __init__(self):
        """Initialize the emotion recognizer."""
        logger.debug("EmotionRecognizer initialized")

    def recognize(self, text: str) -> Tuple[Emotion, float]:
        """Recognize emotion from text.

        Args:
            text: Input text

        Returns:
            Tuple of (emotion_type, confidence)
            confidence is between 0.0 and 1.0
        """
        text_lower = text.lower()

        # Score each emotion based on keyword matches
        scores = {emotion: 0.0 for emotion in Emotion}

        for emotion, keywords in self.EMOTION_KEYWORDS.items():
            for keyword in keywords:
                if keyword in text or keyword in text_lower:
                    scores[emotion] += 1.0

        # Bonus points for punctuation
        exclamation_count = text.count("！") + text.count("!")
        question_count = text.count("？") + text.count("?")
        ellipsis = "..." in text or "。。。" in text

        if exclamation_count >= 2:
            scores[Emotion.EXCITED] += 0.5
        elif exclamation_count == 1:
            scores[Emotion.HAPPY] += 0.3

        if question_count >= 1:
            scores[Emotion.CURIOUS] += 0.5

        if ellipsis:
            scores[Emotion.SAD] += 0.3

        # Find the emotion with highest score
        max_emotion = Emotion.NEUTRAL
        max_score = 0.0

        for emotion, score in scores.items():
            if score > max_score:
                max_score = score
                max_emotion = emotion

        # Calculate confidence (normalize to 0-1 range)
        confidence = min(max_score / 3.0, 1.0) if max_score > 0 else 0.5

        logger.debug(f"Recognized emotion: {max_emotion.value} (confidence: {confidence:.2f}) from text: {text[:50]}...")

        return max_emotion, confidence


# Singleton instance
_recognizer_instance = None


def get_emotion_recognizer() -> EmotionRecognizer:
    """Get the singleton emotion recognizer instance."""
    global _recognizer_instance
    if _recognizer_instance is None:
        _recognizer_instance = EmotionRecognizer()
    return _recognizer_instance
