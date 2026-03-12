"""Volcengine (火山引擎) Streaming ASR Client.

根据官方 Demo 实现的豆包流式语音识别
支持两种模式：
1. 批量模式 - 说完后一次性识别 (VolcengineASRSession)
2. 流式模式 - 边说边识别 (VolcengineStreamingSession)
"""

import json
import uuid
import asyncio
import logging
import struct
import gzip
from typing import Optional, Callable, AsyncGenerator

import numpy as np
from numpy.typing import NDArray
import websockets

from reachy_mini_openclaw.config import config

logger = logging.getLogger(__name__)

# Default sample rate for ASR
ASR_SAMPLE_RATE = 16000

# 音频分片大小 (200ms @ 16kHz = 3200 samples = 6400 bytes)
SEGMENT_DURATION_MS = 200
SEGMENT_SIZE = int(ASR_SAMPLE_RATE * 2 * (SEGMENT_DURATION_MS / 1000))


class VolcengineASR:
    """Volcengine streaming ASR client.
    
    豆包流式语音识别 - 小时版
    """
    
    # Protocol version
    PROTOCOL_VERSION = 0b0001
    
    # Message types (4 bits, high nibble of byte 1)
    MSG_TYPE_CLIENT_FULL_REQUEST = 0b0001
    MSG_TYPE_CLIENT_AUDIO_ONLY_REQUEST = 0b0010
    MSG_TYPE_SERVER_FULL_RESPONSE = 0b1001
    MSG_TYPE_SERVER_ERROR = 0b1111
    
    # Message type specific flags (4 bits, low nibble of byte 1)
    FLAG_NO_SEQUENCE = 0b0000
    FLAG_POS_SEQUENCE = 0b0001
    FLAG_NEG_SEQUENCE = 0b0010
    FLAG_NEG_WITH_SEQUENCE = 0b0011
    
    # Serialization methods (4 bits, high nibble of byte 2)
    SERIAL_NONE = 0b0000
    SERIAL_JSON = 0b0001
    
    # Compression methods (4 bits, low nibble of byte 2)
    COMPRESS_NONE = 0b0000
    COMPRESS_GZIP = 0b0001
    
    def __init__(
        self,
        on_result: Optional[Callable[[str, bool], None]] = None,
        on_error: Optional[Callable[[str], None]] = None,
    ):
        """Initialize the ASR client."""
        self.app_id = config.VOLCENGINE_ASR_APP_ID
        self.access_token = config.VOLCENGINE_ASR_ACCESS_KEY
        self.resource_id = config.VOLCENGINE_ASR_RESOURCE_ID
        self.url = config.VOLCENGINE_ASR_URL
        
        self.on_result = on_result
        self.on_error = on_error
        
        self._ws: Optional[websockets.WebSocketClientProtocol] = None
        self._connected = False
        self._receive_task: Optional[asyncio.Task] = None
        self._seq = 1  # Start from 1, matching demo
        
    @property
    def is_connected(self) -> bool:
        return self._connected and self._ws is not None
        
    async def connect(self) -> bool:
        """Establish WebSocket connection to ASR service."""
        if self._connected:
            return True
            
        if not self.app_id or not self.access_token:
            logger.error("Volcengine ASR credentials not configured")
            return False
            
        # Build headers for authentication (matching demo)
        headers = {
            "X-Api-App-Key": str(self.app_id),
            "X-Api-Access-Key": self.access_token,
            "X-Api-Resource-Id": self.resource_id,
            "X-Api-Request-Id": str(uuid.uuid4()),
        }
        
        logger.info("Connecting to ASR: appid=%s, url=%s", self.app_id, self.url)
        
        try:
            self._ws = await websockets.connect(
                self.url,
                additional_headers=headers,
                max_size=10 * 1024 * 1024,
            )
            self._connected = True
            self._seq = 1  # Reset sequence
            
            # Start receive loop
            self._receive_task = asyncio.create_task(self._receive_loop())
            
            logger.info("Volcengine ASR connected")
            return True
            
        except Exception as e:
            logger.error("Failed to connect to Volcengine ASR: %s", e)
            self._connected = False
            return False
            
    async def disconnect(self) -> None:
        """Close the WebSocket connection."""
        if self._receive_task:
            self._receive_task.cancel()
            try:
                await self._receive_task
            except asyncio.CancelledError:
                pass
            self._receive_task = None
            
        if self._ws:
            try:
                await self._ws.close()
            except Exception as e:
                logger.debug("Error closing WebSocket: %s", e)
            self._ws = None
            
        self._connected = False
        logger.info("Volcengine ASR disconnected")
        
    def _build_header(
        self,
        message_type: int,
        flags: int,
        serialization: int = SERIAL_JSON,
        compression: int = COMPRESS_GZIP,
    ) -> bytes:
        """Build 4-byte protocol header (matching demo)."""
        byte0 = (self.PROTOCOL_VERSION << 4) | 0x01  # version 1, header size = 1 (4 bytes)
        byte1 = (message_type << 4) | flags
        byte2 = (serialization << 4) | compression
        byte3 = 0x00
        return bytes([byte0, byte1, byte2, byte3])
        
    def _build_full_client_request(self) -> bytes:
        """Build full client request with config (matching demo exactly)."""
        # Build JSON config
        payload = {
            "user": {
                "uid": "reachy_pine_user"
            },
            "audio": {
                "format": "pcm",
                "codec": "raw",
                "rate": ASR_SAMPLE_RATE,
                "bits": 16,
                "channel": 1
            },
            "request": {
                "model_name": "bigmodel",
                "enable_itn": True,
                "enable_punc": True,
                "enable_ddc": True,
                "show_utterances": True,
                "enable_nonstream": False
            }
        }
        
        payload_bytes = json.dumps(payload).encode('utf-8')
        compressed_payload = gzip.compress(payload_bytes)
        
        # Build header with POS_SEQUENCE flag
        header = self._build_header(
            self.MSG_TYPE_CLIENT_FULL_REQUEST,
            self.FLAG_POS_SEQUENCE,
            self.SERIAL_JSON,
            self.COMPRESS_GZIP,
        )
        
        # Build request: header + seq (signed int32) + payload_size + payload
        request = bytearray()
        request.extend(header)
        request.extend(struct.pack('>i', self._seq))  # signed int32, big-endian
        request.extend(struct.pack('>I', len(compressed_payload)))
        request.extend(compressed_payload)
        
        logger.debug("Full client request: seq=%d, payload_size=%d", self._seq, len(compressed_payload))
        self._seq += 1  # Increment after building
        
        return bytes(request)
        
    def _build_audio_only_request(self, audio_data: bytes, is_last: bool = False) -> bytes:
        """Build audio-only request (matching demo exactly)."""
        if is_last:
            # Last packet: NEG_WITH_SEQUENCE, negative seq value
            header = self._build_header(
                self.MSG_TYPE_CLIENT_AUDIO_ONLY_REQUEST,
                self.FLAG_NEG_WITH_SEQUENCE,
                self.SERIAL_NONE,
                self.COMPRESS_GZIP,
            )
            seq_value = -self._seq  # Negative value for last packet
        else:
            header = self._build_header(
                self.MSG_TYPE_CLIENT_AUDIO_ONLY_REQUEST,
                self.FLAG_POS_SEQUENCE,
                self.SERIAL_NONE,
                self.COMPRESS_GZIP,
            )
            seq_value = self._seq
            
        # Compress audio
        compressed_audio = gzip.compress(audio_data)
        
        # Build request: header + seq (signed int32) + payload_size + payload
        request = bytearray()
        request.extend(header)
        request.extend(struct.pack('>i', seq_value))  # signed int32, big-endian
        request.extend(struct.pack('>I', len(compressed_audio)))
        request.extend(compressed_audio)
        
        logger.debug("Audio only request: seq=%d (is_last=%s), size=%d", seq_value, is_last, len(compressed_audio))
        
        # Only increment seq if not last packet (matching demo)
        if not is_last:
            self._seq += 1
            
        return bytes(request)
        
    async def send_audio(self, audio_data: NDArray, is_last: bool = False) -> None:
        """Send audio data for recognition."""
        if not self._connected or self._ws is None:
            logger.warning("ASR not connected, cannot send audio")
            return
            
        # Ensure int16 format
        if audio_data.dtype != np.int16:
            audio_data = (audio_data * 32767).astype(np.int16)
            
        raw_audio = audio_data.tobytes()
        
        # First message: send full client request
        if self._seq == 1:
            message = self._build_full_client_request()
            await self._ws.send(message)
            logger.debug("Sent full client request")
        
        # Send audio data as audio-only request
        message = self._build_audio_only_request(raw_audio, is_last)
        await self._ws.send(message)
        logger.debug("Sent audio only request, is_last=%s", is_last)
        
    async def _receive_loop(self) -> None:
        """Receive and process messages from the server."""
        try:
            async for message in self._ws:
                if isinstance(message, bytes):
                    await self._process_binary_message(message)
                else:
                    logger.warning("Unexpected text message: %s", message[:200])
        except websockets.exceptions.ConnectionClosed as e:
            logger.info("ASR connection closed: %s", e)
            self._connected = False
        except Exception as e:
            logger.error("ASR receive error: %s", e)
            self._connected = False
            
    async def _process_binary_message(self, message: bytes) -> None:
        """Process a binary server response message (matching demo parser)."""
        if len(message) < 4:
            logger.warning("Message too short: %d bytes", len(message))
            return
            
        # Parse header
        header_size = message[0] & 0x0f
        message_type = message[1] >> 4
        message_type_specific_flags = message[1] & 0x0f
        serialization_method = message[2] >> 4
        message_compression = message[2] & 0x0f
        
        logger.debug("Received: type=%d, flags=%d, serial=%d, compress=%d", 
                     message_type, message_type_specific_flags, serialization_method, message_compression)
        
        payload = message[header_size * 4:]
        
        # Parse flags
        payload_sequence = 0
        is_last_package = False
        
        if message_type_specific_flags & 0x01:  # POS_SEQUENCE or NEG_WITH_SEQUENCE
            if len(payload) >= 4:
                payload_sequence = struct.unpack('>i', payload[:4])[0]
                payload = payload[4:]
        if message_type_specific_flags & 0x02:  # NEG_SEQUENCE or NEG_WITH_SEQUENCE
            is_last_package = True
            
        # Handle error
        if message_type == self.MSG_TYPE_SERVER_ERROR:
            if len(payload) >= 8:
                error_code = struct.unpack('>i', payload[:4])[0]
                error_size = struct.unpack('>I', payload[4:8])[0]
                error_msg = payload[8:8 + error_size].decode("utf-8") if len(payload) >= 8 + error_size else ""
                logger.error("ASR error [%d]: %s", error_code, error_msg)
                if self.on_error:
                    self.on_error(f"ASR error [{error_code}]: {error_msg}")
            return
            
        # Handle response
        if message_type == self.MSG_TYPE_SERVER_FULL_RESPONSE:
            if len(payload) >= 4:
                payload_size = struct.unpack('>I', payload[:4])[0]
                payload = payload[4:4 + payload_size]
                
        # Decompress if needed
        if message_compression == self.COMPRESS_GZIP:
            try:
                payload = gzip.decompress(payload)
            except Exception as e:
                logger.error("Failed to decompress payload: %s", e)
                return
                
        # Parse JSON
        try:
            if serialization_method == self.SERIAL_JSON and payload:
                response = json.loads(payload.decode("utf-8"))
                logger.debug("Response: %s", json.dumps(response, ensure_ascii=False)[:500])
                
                # Extract text from result
                result = response.get("result", {})
                text = result.get("text", "")
                
                if text and self.on_result:
                    logger.info("ASR result: %s (final=%s, seq=%d)", text, is_last_package, payload_sequence)
                    self.on_result(text, is_last_package)
                    
        except json.JSONDecodeError as e:
            logger.error("Failed to parse response JSON: %s", e)
            logger.debug("Raw payload: %s", payload[:500] if payload else "empty")
        except Exception as e:
            logger.error("Failed to process response: %s", e)


class VolcengineASRSession:
    """High-level ASR session that handles complete transcription.

    Each transcription establishes a new connection following the protocol:
    1. Connect WebSocket
    2. Send full request with config
    3. Send audio data
    4. Receive results
    5. Disconnect

    This ensures clean state for each recognition session.
    """

    def __init__(self):
        self._result_text = ""
        self._result_event = asyncio.Event()
        self._partial_result = ""

    def _on_result(self, text: str, is_final: bool) -> None:
        if is_final:
            self._result_text = text
            self._result_event.set()
        else:
            self._partial_result = text

    def _on_error(self, error: str) -> None:
        logger.error("ASR error: %s", error)
        self._result_event.set()

    async def transcribe(self, audio_data: NDArray) -> str:
        """Transcribe audio data to text."""
        self._result_text = ""
        self._partial_result = ""
        self._result_event.clear()

        asr = VolcengineASR(
            on_result=self._on_result,
            on_error=self._on_error,
        )

        try:
            # Step 1: Establish connection
            if not await asr.connect():
                logger.error("Failed to connect to ASR service")
                return ""

            logger.debug("ASR connection established, sending audio...")

            # Step 2: Send all audio as a single last chunk
            # This will automatically send the full request first (seq=1)
            # Then send the audio as the last chunk (seq=-1)
            await asr.send_audio(audio_data, is_last=True)
            logger.debug("Sent audio for transcription, samples=%d", len(audio_data))

            # Step 3: Wait for final result (with timeout)
            try:
                await asyncio.wait_for(self._result_event.wait(), timeout=5.0)
            except asyncio.TimeoutError:
                logger.warning("ASR timeout, returning partial result: %s", self._partial_result)
                return self._partial_result

            logger.info("ASR transcription complete: %s", self._result_text)
            return self._result_text

        except Exception as e:
            logger.error("Error during transcription: %s", e, exc_info=True)
            return self._partial_result or ""

        finally:
            # Step 4: Always disconnect to ensure clean state for next session
            await asr.disconnect()
            logger.debug("ASR session closed")

    async def close(self) -> None:
        """Close the ASR session (no-op for session-based approach)."""
        pass


class VolcengineStreamingSession:
    """流式 ASR 会话 - 边说边识别

    保持 WebSocket 连接，持续发送音频并实时返回识别结果。
    适用于实时对话场景。

    使用方式：
    ```python
    session = VolcengineStreamingSession()

    # 开始流式识别
    await session.start()

    # 发送音频块 (可以在 VAD 检测到语音时就开始发送)
    async for audio_chunk in audio_stream:
        await session.send_audio(audio_chunk)

    # 获取识别结果 (实时返回)
    async for result in session.results():
        if result.is_final:
            # 最终结果
            print(f"Final: {result.text}")
        else:
            # 中间结果
            print(f"Partial: {result.text}")

    # 结束识别
    await session.stop()
    ```
    """

    def __init__(self):
        self.app_id = config.VOLCENGINE_ASR_APP_ID
        self.access_token = config.VOLCENGINE_ASR_ACCESS_KEY
        self.resource_id = config.VOLCENGINE_ASR_RESOURCE_ID
        self.url = config.VOLCENGINE_ASR_URL

        self._ws: Optional[websockets.WebSocketClientProtocol] = None
        self._connected = False
        self._seq = 1
        self._receive_task: Optional[asyncio.Task] = None

        # 结果队列
        self._result_queue: asyncio.Queue["ASRResult"] = asyncio.Queue()

        # 累积的音频数据 (用于重试)
        self._audio_buffer: list[bytes] = []
        self._sent_last = False

        # 协议常量 (复用 VolcengineASR 的)
        self._protocol_version = 0b0001
        self._msg_type_full_request = 0b0001
        self._msg_type_audio_request = 0b0010
        self._msg_type_response = 0b1001
        self._msg_type_error = 0b1111
        self._flag_pos_sequence = 0b0001
        self._flag_neg_with_sequence = 0b0011
        self._serial_json = 0b0001
        self._compress_gzip = 0b0001

    async def start(self) -> bool:
        """启动流式识别会话"""
        if not self.app_id or not self.access_token:
            logger.error("Volcengine ASR credentials not configured")
            return False

        headers = {
            "X-Api-App-Key": str(self.app_id),
            "X-Api-Access-Key": self.access_token,
            "X-Api-Resource-Id": self.resource_id,
            "X-Api-Request-Id": str(uuid.uuid4()),
        }

        try:
            self._ws = await websockets.connect(
                self.url,
                additional_headers=headers,
                max_size=10 * 1024 * 1024,
            )
            self._connected = True
            self._seq = 1
            self._audio_buffer.clear()
            self._sent_last = False

            # 发送初始配置请求
            await self._send_full_request()

            # 启动接收循环
            self._receive_task = asyncio.create_task(self._receive_loop())

            logger.info("Volcengine streaming ASR started")
            return True

        except Exception as e:
            logger.error("Failed to start streaming ASR: %s", e)
            self._connected = False
            return False

    async def stop(self) -> None:
        """停止流式识别会话"""
        # 发送结束信号
        if self._connected and self._ws and not self._sent_last:
            try:
                # 发送空音频表示结束
                empty_audio = b'\x00' * SEGMENT_SIZE
                await self._send_audio(empty_audio, is_last=True)
                self._sent_last = True
            except Exception as e:
                logger.debug("Error sending last packet: %s", e)

        # 等待接收完成
        if self._receive_task:
            self._receive_task.cancel()
            try:
                await self._receive_task
            except asyncio.CancelledError:
                pass
            self._receive_task = None

        # 关闭连接
        if self._ws:
            try:
                await self._ws.close()
            except Exception as e:
                logger.debug("Error closing WebSocket: %s", e)
            self._ws = None

        self._connected = False
        logger.info("Volcengine streaming ASR stopped")

    def results(self) -> AsyncGenerator["ASRResult", None]:
        """获取识别结果 (异步生成器)"""
        while True:
            try:
                result = asyncio.run_until_complete(
                    asyncio.wait_for(self._result_queue.get(), timeout=1.0)
                )
                if result.is_final and result.text:
                    # 清理队列，保留最后一次最终结果
                    while not self._result_queue.empty():
                        try:
                            self._result_queue.get_nowait()
                        except asyncio.QueueEmpty:
                            break
                    yield result
                    break
                elif result.text:
                    yield result
            except asyncio.TimeoutError:
                continue
            except StopIteration:
                break

    async def send_audio(self, audio_data: NDArray, is_last: bool = False) -> None:
        """发送音频数据"""
        if not self._connected or self._ws is None:
            logger.warning("ASR not connected, cannot send audio")
            return

        # 转换为 int16 bytes
        if audio_data.dtype != np.int16:
            audio_data = (audio_data * 32767).astype(np.int16)
        raw_audio = audio_data.tobytes()

        # 分片发送
        for i in range(0, len(raw_audio), SEGMENT_SIZE):
            chunk = raw_audio[i:i + SEGMENT_SIZE]
            is_chunk_last = is_last and (i + SEGMENT_SIZE >= len(raw_audio))

            await self._send_audio(chunk, is_last=is_chunk_last)

            # 非最后包之间添加小延迟，模拟实时流
            if not is_chunk_last:
                await asyncio.sleep(SEGMENT_DURATION_MS / 1000 * 0.9)

    async def _send_full_request(self) -> None:
        """发送初始配置请求"""
        payload = {
            "user": {"uid": "reachy_pine_streaming"},
            "audio": {
                "format": "pcm",
                "codec": "raw",
                "rate": ASR_SAMPLE_RATE,
                "bits": 16,
                "channel": 1
            },
            "request": {
                "model_name": "bigmodel",
                "enable_itn": True,
                "enable_punc": True,
                "enable_ddc": True,
                "show_utterances": True,
                "enable_nonstream": False
            }
        }

        payload_bytes = json.dumps(payload).encode('utf-8')
        compressed = gzip.compress(payload_bytes)

        # 构建头部
        header = self._build_header(
            self._msg_type_full_request,
            self._flag_pos_sequence,
            self._serial_json,
            self._compress_gzip,
        )

        request = bytearray()
        request.extend(header)
        request.extend(struct.pack('>i', self._seq))
        request.extend(struct.pack('>I', len(compressed)))
        request.extend(compressed)

        await self._ws.send(bytes(request))
        logger.debug("Sent full request, seq=%d", self._seq)
        self._seq += 1

    async def _send_audio(self, audio_data: bytes, is_last: bool = False) -> None:
        """发送音频请求"""
        if is_last:
            header = self._build_header(
                self._msg_type_audio_request,
                self._flag_neg_with_sequence,
                0,
                self._compress_gzip,
            )
            seq_value = -self._seq
        else:
            header = self._build_header(
                self._msg_type_audio_request,
                self._flag_pos_sequence,
                0,
                self._compress_gzip,
            )
            seq_value = self._seq

        compressed = gzip.compress(audio_data)

        request = bytearray()
        request.extend(header)
        request.extend(struct.pack('>i', seq_value))
        request.extend(struct.pack('>I', len(compressed)))
        request.extend(compressed)

        await self._ws.send(bytes(request))
        logger.debug("Sent audio, seq=%d, is_last=%s, size=%d",
                     seq_value, is_last, len(audio_data))

        if not is_last:
            self._seq += 1

    def _build_header(self, message_type: int, flags: int,
                      serialization: int, compression: int) -> bytes:
        """构建协议头"""
        byte0 = (self._protocol_version << 4) | 0x01
        byte1 = (message_type << 4) | flags
        byte2 = (serialization << 4) | compression
        byte3 = 0x00
        return bytes([byte0, byte1, byte2, byte3])

    async def _receive_loop(self) -> None:
        """接收识别结果"""
        try:
            async for message in self._ws:
                if isinstance(message, bytes):
                    await self._process_response(message)
                else:
                    logger.warning("Unexpected message type: %s", type(message))
        except websockets.exceptions.ConnectionClosed as e:
            logger.info("ASR connection closed: %s", e)
        except Exception as e:
            logger.error("ASR receive error: %s", e)

    async def _process_response(self, message: bytes) -> None:
        """处理识别响应"""
        if len(message) < 4:
            return

        header_size = message[0] & 0x0f
        message_type = message[1] >> 4
        flags = message[1] & 0x0f
        serialization = message[2] >> 4
        compression = message[2] & 0x0f

        payload = message[header_size * 4:]

        # 解析序列号和结束标志
        is_last = False
        if flags & 0x01 and len(payload) >= 4:
            payload = payload[4:]
        if flags & 0x02:
            is_last = True

        # 处理错误
        if message_type == self._msg_type_error:
            if len(payload) >= 8:
                error_code = struct.unpack('>i', payload[:4])[0]
                error_size = struct.unpack('>I', payload[4:8])[0]
                error_msg = payload[8:8 + error_size].decode("utf-8") if len(payload) >= 8 + error_size else ""
                logger.error("ASR error [%d]: %s", error_code, error_msg)
            return

        # 处理响应
        if message_type == self._msg_type_response:
            if len(payload) >= 4:
                payload_size = struct.unpack('>I', payload[:4])[0]
                payload = payload[4:4 + payload_size]

        # 解压
        if compression == self._compress_gzip:
            try:
                payload = gzip.decompress(payload)
            except Exception as e:
                logger.error("Decompress error: %s", e)
                return

        # 解析 JSON
        if serialization == self._serial_json and payload:
            try:
                response = json.loads(payload.decode("utf-8"))
                result = response.get("result", {})
                text = result.get("text", "")

                if text:
                    # 从响应中获取 is_final 标志
                    is_final = result.get("is_final", is_last)

                    asr_result = ASRResult(text=text, is_final=is_final)
                    await self._result_queue.put(asr_result)

                    logger.debug("ASR result: %s (final=%s)", text[:50], is_final)

            except Exception as e:
                logger.error("Parse error: %s", e)


class ASRResult:
    """ASR 识别结果"""

    def __init__(self, text: str, is_final: bool = False):
        self.text = text
        self.is_final = is_final

    def __repr__(self):
        return f"ASRResult(text='{self.text[:30]}...', is_final={self.is_final})"
