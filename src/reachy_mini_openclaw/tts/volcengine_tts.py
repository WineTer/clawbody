"""Volcengine (火山引擎) TTS client for Reachy Pine.

流式语音合成，支持参数调整（语速、音量）。
"""

import asyncio
import json
import logging
import struct
import uuid
from typing import AsyncGenerator, Optional

import websockets

from reachy_mini_openclaw.config import config

logger = logging.getLogger(__name__)


class VolcengineTTS:
    """Volcengine streaming TTS client.

    使用火山引擎 WebSocket TTS API 进行语音合成。
    支持流式输出和参数调整。
    """

    # TTS API URL
    TTS_WS_URL = "wss://openspeech.bytedance.com/api/v3/tts/unidirectional/stream"

    def __init__(
        self,
        app_id: Optional[str] = None,
        access_token: Optional[str] = None,
        voice_type: Optional[str] = None,
    ):
        """Initialize the TTS client.

        Args:
            app_id: Volcengine TTS App ID (from config if None)
            access_token: Volcengine TTS Access Token (from config if None)
            voice_type: Voice type/speaker (from config if None)
        """
        self.app_id = app_id or config.VOLCENGINE_TTS_APP_ID
        self.access_token = access_token or getattr(config, 'VOLCENGINE_TTS_ACCESS_TOKEN', '')
        self.voice_type = voice_type or getattr(config, 'VOLCENGINE_TTS_VOICE_TYPE', 'zh_female_cancan_mars_bigtts')

        # Check credentials
        if not self.app_id or not self.access_token:
            logger.warning("Volcengine TTS credentials not configured")

    def set_voice_type(self, voice_type: str):
        """Change the voice type.

        Args:
            voice_type: New voice type to use
        """
        self.voice_type = voice_type
        logger.info(f"VolcengineTTS voice type changed to: {voice_type}")

    def _get_resource_id(self) -> str:
        """Get the appropriate resource ID based on voice type."""
        if self.voice_type.startswith("zh_"):
            return "volc.service_type.10029"
        return "volc.megatts.default"

    async def synthesize(
        self,
        text: str,
        speed: float = 1.0,
        volume: float = 1.0
    ) -> bytes:
        """Synthesize speech from text (non-streaming).

        Args:
            text: Text to synthesize
            speed: Speech speed ratio (0.5-2.0)
            volume: Volume ratio (0.5-2.0)

        Returns:
            Complete audio data (PCM 24kHz, 16-bit, mono)

        Raises:
            Exception: If synthesis fails
        """
        if not self.app_id or not self.access_token:
            logger.error("Volcengine TTS credentials not configured")
            raise Exception("TTS credentials not configured")

        reqid = str(uuid.uuid4())
        logger.info(f"[TTS] Starting synthesis: reqid={reqid}, text_length={len(text)}, voice={self.voice_type}")

        # Build request
        request_payload = self._build_request_payload(text, speed, volume)
        payload_bytes = json.dumps(request_payload).encode('utf-8')
        frame = self._build_frame(payload_bytes)

        audio_chunks = []
        session_finished = False

        try:
            async with websockets.connect(
                self.TTS_WS_URL,
                additional_headers=self._build_headers(reqid),
                close_timeout=10.0
            ) as ws:
                logger.info("[TTS] WebSocket connected")

                # Send request
                await ws.send(frame)
                logger.info("[TTS] Request sent")

                # Receive response
                last_msg_time = asyncio.get_event_loop().time()

                while not session_finished:
                    try:
                        msg = await asyncio.wait_for(ws.recv(), timeout=5.0)
                        last_msg_time = asyncio.get_event_loop().time()
                    except asyncio.TimeoutError:
                        if asyncio.get_event_loop().time() - last_msg_time > 2.0:
                            logger.info("[TTS] Receive timeout")
                            break
                        continue

                    if isinstance(msg, str):
                        logger.warning(f"[TTS] Received text: {msg[:100]}")
                        continue

                    if len(msg) < 4:
                        logger.warning(f"[TTS] Message too short: {len(msg)} bytes")
                        continue

                    # Parse message inline (following decoration-ai pattern)
                    try:
                        import io
                        buffer = io.BytesIO(msg)

                        # Read protocol header
                        byte0 = buffer.read(1)[0]
                        version = (byte0 >> 4) & 0x0F
                        header_size = byte0 & 0x0F

                        byte1 = buffer.read(1)[0]
                        msg_type = (byte1 >> 4) & 0x0F
                        flags = byte1 & 0x0F

                        byte2 = buffer.read(1)[0]
                        # serialization = (byte2 >> 4) & 0x0F
                        # compression = byte2 & 0x0F

                        byte3 = buffer.read(1)[0]

                        logger.debug(f"[TTS] Header: v={version}, hs={header_size}, mt={msg_type}, f={flags}")

                        # Skip remaining header bytes
                        skip_bytes = (header_size * 4) - 4
                        if skip_bytes > 0:
                            buffer.read(skip_bytes)

                        # Check event flag
                        if flags & 0b0100:
                            event_bytes = buffer.read(4)
                            if len(event_bytes) == 4:
                                event = struct.unpack(">i", event_bytes)[0]
                                logger.debug(f"[TTS] Event: {event}")
                                if msg_type == 9 and event == 152:  # SessionFinished
                                    logger.info("[TTS] Session finished")
                                    session_finished = True
                                    break

                            # Skip session_id
                            session_id_size_bytes = buffer.read(4)
                            if len(session_id_size_bytes) == 4:
                                session_id_size = struct.unpack(">I", session_id_size_bytes)[0]
                                if session_id_size > 0:
                                    buffer.read(session_id_size)

                        # Read sequence if present
                        if msg_type in [0b1011, 0b1001] and flags in [0b0001, 0b0011]:
                            sequence_bytes = buffer.read(4)
                            if len(sequence_bytes) == 4:
                                sequence = struct.unpack(">i", sequence_bytes)[0]
                                logger.debug(f"[TTS] Sequence: {sequence}")

                        # Read payload size
                        payload_size_bytes = buffer.read(4)
                        if len(payload_size_bytes) < 4:
                            logger.warning("[TTS] Cannot read payload size")
                            continue

                        payload_size = struct.unpack(">I", payload_size_bytes)[0]
                        logger.debug(f"[TTS] Payload size: {payload_size}")

                        # Read payload
                        payload = buffer.read(payload_size)

                        if len(payload) == 0:
                            logger.debug("[TTS] Empty payload")
                            continue

                        # Handle different message types
                        if msg_type == 0b1011:  # Audio data
                            # Try JSON first
                            try:
                                json_str = payload.decode('utf-8')
                                json_data = json.loads(json_str)
                                if 'audio' in json_data:
                                    audio_bytes = bytes.fromhex(json_data['audio'])
                                    audio_chunks.append(audio_bytes)
                                    logger.info(f"[TTS] Got audio chunk from JSON: {len(audio_bytes)} bytes")
                                elif 'text' in json_data:
                                    logger.debug(f"[TTS] Text event: {json_data['text']}")
                            except:
                                # Raw audio data
                                audio_chunks.append(payload)
                                logger.info(f"[TTS] Got raw audio chunk: {len(payload)} bytes")

                        elif msg_type == 0b1001:
                            logger.debug("[TTS] Full server response")
                        elif msg_type == 0b1111:
                            error_msg = payload.decode('utf-8', errors='ignore')
                            logger.error(f"[TTS] Server error: {error_msg}")
                            raise Exception(f"Volcengine TTS error: {error_msg}")

                    except Exception as e:
                        logger.error(f"[TTS] Parse error: {e}")
                        import traceback
                        traceback.print_exc()

        except websockets.exceptions.ConnectionClosed:
            logger.info("[TTS] WebSocket closed")
        except Exception as e:
            logger.error(f"[TTS] WebSocket error: {e}")
            raise

        if not audio_chunks:
            raise Exception("No audio data received")

        audio_data = b"".join(audio_chunks)
        logger.info(f"[TTS] Synthesis complete: {len(audio_data)} bytes, {len(audio_chunks)} chunks")

        return audio_data

    def _build_request_payload(self, text: str, speed: float = 1.0, volume: float = 1.0) -> dict:
        """Build the TTS request payload.

        Args:
            text: Text to synthesize
            speed: Speech speed ratio (0.5-2.0)
            volume: Volume ratio (0.5-2.0)

        Returns:
            Request payload dictionary
        """
        # Clamp parameters to valid ranges
        speed = max(0.5, min(2.0, speed))
        volume = max(0.5, min(2.0, volume))

        return {
            'user': {
                'uid': str(uuid.uuid4())
            },
            'req_params': {
                'text': text,
                'speaker': self.voice_type,
                'model': 'seed-tts-1.1',
                'speed_ratio': speed,
                'volume_ratio': volume,
                'audio_params': {
                    'format': 'pcm',
                    'sample_rate': 24000,
                    'enable_timestamp': True
                },
                'additions': json.dumps({
                    'disable_markdown_filter': False
                })
            }
        }

    def _build_frame(self, payload: bytes) -> bytes:
        """Build WebSocket frame with protocol header.

        Args:
            payload: JSON payload bytes

        Returns:
            Complete frame with header
        """
        # Protocol header
        version = 1
        header_size = 1
        msg_type = 0b1
        flags = 0b0000
        serialization = 1  # JSON
        compression = 0

        byte0 = (version << 4) | header_size
        byte1 = (msg_type << 4) | flags
        byte2 = (serialization << 4) | compression

        header = bytes([byte0, byte1, byte2])
        padding_size = (header_size * 4) - 3
        header += b'\x00' * padding_size

        # Add payload size
        payload_size = len(payload)
        header += struct.pack(">I", payload_size)

        return header + payload

    def _build_headers(self, reqid: str) -> dict:
        """Build WebSocket headers for authentication.

        Args:
            reqid: Request ID

        Returns:
            Headers dictionary
        """
        return {
            'X-Api-App-Id': self.app_id,
            'X-Api-Access-Key': self.access_token,
            'X-Api-Resource-Id': self._get_resource_id(),
            'X-Api-Connect-Id': reqid
        }

    async def synthesize_stream(
        self,
        text: str,
        speed: float = 1.0,
        volume: float = 1.0
    ) -> AsyncGenerator[bytes, None]:
        """Synthesize speech from text (streaming).

        Args:
            text: Text to synthesize
            speed: Speech speed ratio (0.5-2.0)
            volume: Volume ratio (0.5-2.0)

        Yields:
            Audio chunks (PCM 24kHz, 16-bit, mono)

        Raises:
            Exception: If synthesis fails
        """
        # For streaming, we can use the same implementation and yield chunks
        audio_data = await self.synthesize(text, speed, volume)

        # Yield in chunks for compatibility
        chunk_size = 24000  # 1 second of audio
        for i in range(0, len(audio_data), chunk_size):
            yield audio_data[i:i+chunk_size]
