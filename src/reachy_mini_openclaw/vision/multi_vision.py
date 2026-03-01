"""Multi-backend vision system supporting multiple vision models.

Supports:
- Local SmolVLM2 models
- OpenAI Vision API (GPT-4o, GPT-4o-mini)
- Claude Vision API
- Google Gemini Vision
- OpenClaw gateway (fallback)
"""

import base64
import logging
from typing import Optional, Dict, Any
from dataclasses import dataclass
from enum import Enum

import cv2
import numpy as np
from numpy.typing import NDArray


logger = logging.getLogger(__name__)


class VisionBackend(Enum):
    """Vision backend types."""
    LOCAL_SMOLVLM = "local_smolvlm"
    OPENAI = "openai"
    CLAUDE = "claude"
    GEMINI = "gemini"
    OPENCLAW = "openclaw"


@dataclass
class VisionResult:
    """Vision processing result."""
    description: str
    source: str
    backend: VisionBackend
    success: bool
    error: Optional[str] = None


class OpenAIVisionClient:
    """OpenAI Vision API client."""

    def __init__(self, api_key: str, model: str = "gpt-4o-mini"):
        self.api_key = api_key
        self.model = model
        self._client = None

    def _get_client(self):
        """Lazy import and initialize client."""
        if self._client is None:
            from openai import OpenAI
            self._client = OpenAI(api_key=self.api_key)
        return self._client

    def describe_image(self, image_b64: str, prompt: str = "Describe what you see.") -> str:
        """Describe image using OpenAI Vision API."""
        try:
            client = self._get_client()
            response = client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"}
                            }
                        ]
                    }
                ],
                max_tokens=300
            )
            return response.choices[0].message.content
        except Exception as e:
            logger.error(f"OpenAI Vision error: {e}")
            raise


class ClaudeVisionClient:
    """Claude Vision API client."""

    def __init__(self, api_key: str, model: str = "claude-3-5-sonnet-20241022"):
        self.api_key = api_key
        self.model = model
        self._client = None

    def _get_client(self):
        """Lazy import and initialize client."""
        if self._client is None:
            from anthropic import Anthropic
            self._client = Anthropic(api_key=self.api_key)
        return self._client

    def describe_image(self, image_b64: str, prompt: str = "Describe what you see.") -> str:
        """Describe image using Claude Vision API."""
        try:
            client = self._get_client()
            response = client.messages.create(
                model=self.model,
                max_tokens=300,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": "image/jpeg",
                                    "data": image_b64
                                }
                            }
                        ]
                    }
                ]
            )
            return response.content[0].text
        except Exception as e:
            logger.error(f"Claude Vision error: {e}")
            raise


class GeminiVisionClient:
    """Google Gemini Vision API client."""

    def __init__(self, api_key: str, model: str = "gemini-2.0-flash-exp"):
        self.api_key = api_key
        self.model = model
        self._client = None

    def _get_client(self):
        """Lazy import and initialize client."""
        if self._client is None:
            import google.generativeai as genai
            genai.configure(api_key=self.api_key)
            self._client = genai.GenerativeModel(self.model)
        return self._client

    def describe_image(self, image_b64: str, prompt: str = "Describe what you see.") -> str:
        """Describe image using Gemini Vision API."""
        try:
            client = self._get_client()
            import base64
            image_bytes = base64.b64decode(image_b64)

            from PIL import Image
            import io
            img = Image.open(io.BytesIO(image_bytes))

            response = client.generate_content([
                prompt,
                img
            ])
            return response.text
        except Exception as e:
            logger.error(f"Gemini Vision error: {e}")
            raise


class MultiVisionProcessor:
    """Multi-backend vision processor.

    Automatically tries multiple vision backends in order:
    1. Local SmolVLM2 (fastest, free)
    2. OpenAI Vision API (if API key provided)
    3. Claude Vision API (if API key provided)
    4. Gemini Vision API (if API key provided)
    5. OpenClaw gateway (fallback)
    """

    def __init__(
        self,
        local_vision_manager=None,
        openai_api_key: Optional[str] = None,
        claude_api_key: Optional[str] = None,
        gemini_api_key: Optional[str] = None,
        preferred_backend: Optional[VisionBackend] = None,
    ):
        """Initialize multi-vision processor.

        Args:
            local_vision_manager: Local SmolVLM2 vision manager
            openai_api_key: OpenAI API key for vision
            claude_api_key: Anthropic API key for Claude vision
            gemini_api_key: Google API key for Gemini vision
            preferred_backend: Force specific backend
        """
        self.local_vision = local_vision_manager
        self.preferred_backend = preferred_backend

        # Initialize clients
        self.openai_client = OpenAIVisionClient(openai_api_key) if openai_api_key else None
        self.claude_client = ClaudeVisionClient(claude_api_key) if claude_api_key else None
        self.gemini_client = GeminiVisionClient(gemini_api_key) if gemini_api_key else None

    def describe_image(
        self,
        cv2_image: NDArray[np.uint8],
        prompt: str = "Describe what you see in this image. Be concise (2-3 sentences)."
    ) -> VisionResult:
        """Describe image using available vision backends.

        Args:
            cv2_image: OpenCV image (BGR format)
            prompt: Question/prompt to ask about the image

        Returns:
            VisionResult with description and source info
        """
        # Convert to JPEG bytes
        success, jpeg_buffer = cv2.imencode('.jpg', cv2_image, [cv2.IMWRITE_JPEG_QUALITY, 85])
        if not success:
            return VisionResult(
                description="Failed to encode image",
                source="encode_error",
                backend=VisionBackend.LOCAL_SMOLVLM,
                success=False,
                error="Image encoding failed"
            )

        image_b64 = base64.b64encode(jpeg_buffer.tobytes()).decode('utf-8')

        # Try backends in order
        backends = self._get_backend_order()

        for backend in backends:
            try:
                if backend == VisionBackend.LOCAL_SMOLVLM:
                    result = self._try_local_vision(cv2_image, prompt)
                elif backend == VisionBackend.OPENAI and self.openai_client:
                    result = self._try_openai(image_b64, prompt)
                elif backend == VisionBackend.CLAUDE and self.claude_client:
                    result = self._try_claude(image_b64, prompt)
                elif backend == VisionBackend.GEMINI and self.gemini_client:
                    result = self._try_gemini(image_b64, prompt)
                else:
                    continue

                if result.success:
                    logger.info(f"Vision success using {result.backend.value}: {result.description[:50]}...")
                    return result

            except Exception as e:
                logger.warning(f"Backend {backend.value} failed: {e}")
                continue

        # All backends failed
        return VisionResult(
            description="All vision backends failed",
            source="none",
            backend=VisionBackend.LOCAL_SMOLVLM,
            success=False,
            error="No vision backend available"
        )

    def _try_local_vision(self, cv2_image: NDArray[np.uint8], prompt: str) -> VisionResult:
        """Try local SmolVLM2 vision."""
        if self.local_vision is None:
            raise ValueError("Local vision not available")

        description = self.local_vision.process_now(prompt)
        if description and not description.startswith(("Vision", "Failed", "Error", "GPU")):
            return VisionResult(
                description=description,
                source="local_smolvlm",
                backend=VisionBackend.LOCAL_SMOLVLM,
                success=True
            )
        raise ValueError("Local vision processing failed")

    def _try_openai(self, image_b64: str, prompt: str) -> VisionResult:
        """Try OpenAI Vision API."""
        description = self.openai_client.describe_image(image_b64, prompt)
        return VisionResult(
            description=description,
            source="openai",
            backend=VisionBackend.OPENAI,
            success=True
        )

    def _try_claude(self, image_b64: str, prompt: str) -> VisionResult:
        """Try Claude Vision API."""
        description = self.claude_client.describe_image(image_b64, prompt)
        return VisionResult(
            description=description,
            source="claude",
            backend=VisionBackend.CLAUDE,
            success=True
        )

    def _try_gemini(self, image_b64: str, prompt: str) -> VisionResult:
        """Try Gemini Vision API."""
        description = self.gemini_client.describe_image(image_b64, prompt)
        return VisionResult(
            description=description,
            source="gemini",
            backend=VisionBackend.GEMINI,
            success=True
        )

    def _get_backend_order(self) -> list[VisionBackend]:
        """Get backend order to try."""
        if self.preferred_backend:
            return [self.preferred_backend]

        order = [VisionBackend.LOCAL_SMOLVLM]

        # Add API backends if available
        if self.openai_client:
            order.append(VisionBackend.OPENAI)
        if self.claude_client:
            order.append(VisionBackend.CLAUDE)
        if self.gemini_client:
            order.append(VisionBackend.GEMINI)

        return order


def create_multi_vision_processor(
    local_vision_manager=None,
    openai_api_key: Optional[str] = None,
    claude_api_key: Optional[str] = None,
    gemini_api_key: Optional[str] = None,
    preferred_backend: Optional[str] = None,
) -> MultiVisionProcessor:
    """Create multi-vision processor.

    Args:
        local_vision_manager: Local SmolVLM2 vision manager
        openai_api_key: OpenAI API key (from env if None)
        claude_api_key: Anthropic API key (from env if None)
        gemini_api_key: Google API key (from env if None)
        preferred_backend: Force specific backend ("local", "openai", "claude", "gemini")

    Returns:
        Configured MultiVisionProcessor
    """
    import os

    # Get API keys from env if not provided
    if not openai_api_key:
        openai_api_key = os.getenv("OPENAI_API_KEY")
    if not claude_api_key:
        claude_api_key = os.getenv("ANTHROPIC_API_KEY")
    if not gemini_api_key:
        gemini_api_key = os.getenv("GEMINI_API_KEY")

    # Parse preferred backend
    backend = None
    if preferred_backend:
        backend_map = {
            "local": VisionBackend.LOCAL_SMOLVLM,
            "openai": VisionBackend.OPENAI,
            "claude": VisionBackend.CLAUDE,
            "gemini": VisionBackend.GEMINI,
        }
        backend = backend_map.get(preferred_backend.lower())

    return MultiVisionProcessor(
        local_vision_manager=local_vision_manager,
        openai_api_key=openai_api_key,
        claude_api_key=claude_api_key,
        gemini_api_key=gemini_api_key,
        preferred_backend=backend,
    )
