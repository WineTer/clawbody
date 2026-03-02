"""Video recorder with audio for Reachy Mini.

Records video from camera and audio from microphone,
saves to a single video file with audio.

Usage:
    from video_recorder import VideoRecorder

    recorder = VideoRecorder(camera_worker)

    # Start recording
    recorder.start_recording()

    # ... wait ...

    # Stop and save
    output_path = recorder.stop_recording()
    print(f"Saved to {output_path}")
"""

import os
import queue
import time
import threading
import logging
from datetime import datetime
from typing import Optional

import cv2
import numpy as np
import sounddevice as sd
import scipy.io.wavfile as wavfile

logger = logging.getLogger(__name__)


class VideoRecorder:
    """Records video with audio from Reachy Mini.

    Records video frames from camera_worker and audio from microphone,
    then combines them into a single video file using ffmpeg.
    """

    def __init__(self, camera_worker, output_dir: str = "recordings"):
        """Initialize video recorder.

        Args:
            camera_worker: CameraWorker instance to get video frames from
            output_dir: Directory to save recordings (default: "recordings")
        """
        self.camera_worker = camera_worker
        self.output_dir = output_dir

        # Recording state
        self._is_recording = False
        self._video_thread: Optional[threading.Thread] = None
        self._audio_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()

        # Video data
        self._video_frames: list = []
        self._frame_times: list = []
        self._video_fps = 20  # Target FPS

        # Audio data
        self._audio_buffer: list = []
        self._audio_samplerate = 16000
        self._audio_channels = 1

        # Paths for current recording
        self._current_video_path: Optional[str] = None
        self._current_audio_path: Optional[str] = None
        self._current_output_path: Optional[str] = None

        # Ensure output directory exists
        os.makedirs(output_dir, exist_ok=True)

    @property
    def is_recording(self) -> bool:
        """Check if currently recording."""
        return self._is_recording

    def start_recording(self) -> str:
        """Start recording video and audio.

        Returns:
            Path where the final video will be saved
        """
        if self._is_recording:
            logger.warning("Already recording")
            return self._current_output_path or ""

        # Generate output paths
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        base_name = f"recording_{timestamp}"
        self._current_video_path = os.path.join(self.output_dir, f"{base_name}_video.mp4")
        self._current_audio_path = os.path.join(self.output_dir, f"{base_name}_audio.wav")
        self._current_output_path = os.path.join(self.output_dir, f"{base_name}.mp4")

        # Clear previous data
        self._video_frames.clear()
        self._frame_times.clear()
        self._audio_buffer.clear()
        self._stop_event.clear()

        # Start recording
        self._is_recording = True

        # Start video capture thread
        self._video_thread = threading.Thread(target=self._video_capture_loop, daemon=True)
        self._video_thread.start()

        # Start audio capture thread
        self._audio_thread = threading.Thread(target=self._audio_capture_loop, daemon=True)
        self._audio_thread.start()

        logger.info(f"Started recording: {self._current_output_path}")
        return self._current_output_path

    def stop_recording(self) -> Optional[str]:
        """Stop recording and save video with audio.

        Returns:
            Path to the saved video file, or None if failed
        """
        if not self._is_recording:
            logger.warning("Not recording")
            return None

        # Stop recording
        self._is_recording = False
        self._stop_event.set()

        # Wait for threads to finish
        if self._video_thread:
            self._video_thread.join(timeout=2.0)
        if self._audio_thread:
            self._audio_thread.join(timeout=2.0)

        # Save the recording
        output_path = self._save_recording()

        logger.info(f"Recording saved: {output_path}")
        return output_path

    def _video_capture_loop(self):
        """Capture video frames from camera worker."""
        last_frame_time = time.time()
        frame_interval = 1.0 / self._video_fps

        while not self._stop_event.is_set():
            try:
                current_time = time.time()

                # Control frame rate
                elapsed = current_time - last_frame_time
                if elapsed < frame_interval:
                    time.sleep(frame_interval - elapsed)
                    continue

                # Get frame from camera worker
                frame = self.camera_worker.get_latest_frame()

                if frame is not None:
                    self._video_frames.append(frame.copy())
                    self._frame_times.append(current_time)
                    last_frame_time = current_time
                else:
                    time.sleep(0.01)

            except Exception as e:
                logger.error(f"Video capture error: {e}")
                time.sleep(0.1)

    def _audio_capture_loop(self):
        """Capture audio from microphone using sounddevice."""
        audio_queue = queue.Queue()

        def audio_callback(indata, frames, time_info, status):
            if status:
                logger.warning(f"Audio status: {status}")
            audio_queue.put(indata.copy())

        try:
            # Find ReSpeaker or default device
            device_id = self._get_audio_device()

            with sd.InputStream(
                device=device_id,
                samplerate=self._audio_samplerate,
                channels=self._audio_channels,
                callback=audio_callback,
            ):
                while not self._stop_event.is_set():
                    try:
                        data = audio_queue.get(timeout=0.1)
                        self._audio_buffer.append(data)
                    except queue.Empty:
                        continue

        except Exception as e:
            logger.error(f"Audio capture error: {e}")

    def _get_audio_device(self) -> Optional[int]:
        """Find the best audio input device."""
        devices = sd.query_devices()

        # Try to find ReSpeaker or Reachy Mini Audio
        for idx, dev in enumerate(devices):
            if dev["max_input_channels"] > 0:
                name_lower = dev["name"].lower()
                if "respeaker" in name_lower or "reachy" in name_lower:
                    logger.info(f"Using audio device: {dev['name']}")
                    return idx

        # Use default
        logger.info("Using default audio device")
        return None

    def _save_recording(self) -> Optional[str]:
        """Save video and audio, then combine them."""
        if not self._video_frames:
            logger.warning("No video frames recorded")
            return None

        try:
            # Save video
            self._save_video()

            # Save audio
            self._save_audio()

            # Combine with ffmpeg
            return self._combine_video_audio()

        except Exception as e:
            logger.error(f"Failed to save recording: {e}")
            return None

    def _save_video(self):
        """Save video frames to file."""
        if not self._video_frames:
            return

        # Get frame dimensions
        h, w = self._video_frames[0].shape[:2]

        # Create video writer
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        out = cv2.VideoWriter(
            self._current_video_path,
            fourcc,
            self._video_fps,
            (w, h)
        )

        # Write frames
        for frame in self._video_frames:
            # Convert BGR to RGB if needed (OpenCV uses BGR)
            out.write(frame)

        out.release()
        logger.info(f"Saved video: {len(self._video_frames)} frames")

    def _save_audio(self):
        """Save audio data to WAV file."""
        if not self._audio_buffer:
            logger.warning("No audio recorded")
            return

        # Concatenate audio chunks
        audio_data = np.concatenate(self._audio_buffer, axis=0)

        # Convert to 16-bit PCM
        audio_int16 = (audio_data * 32767).astype(np.int16)

        # Save as WAV
        wavfile.write(self._current_audio_path, self._audio_samplerate, audio_int16)
        logger.info(f"Saved audio: {len(audio_data)} samples")

    def _combine_video_audio(self) -> str:
        """Combine video and audio using ffmpeg."""
        import subprocess
        import shutil

        output_path = self._current_output_path

        # Check if ffmpeg is available
        if not shutil.which('ffmpeg'):
            logger.warning("ffmpeg not found, saving video and audio separately")
            # Rename video to final output path
            if os.path.exists(self._current_video_path):
                final_video = self._current_output_path.replace('.mp4', '_video_only.mp4')
                os.rename(self._current_video_path, final_video)
                logger.info(f"Video saved (no audio): {final_video}")
                if os.path.exists(self._current_audio_path):
                    logger.info(f"Audio saved separately: {self._current_audio_path}")
                    return final_video
                return final_video
            return self._current_video_path

        # Check if we have audio
        has_audio = os.path.exists(self._current_audio_path) and os.path.getsize(self._current_audio_path) > 0

        if has_audio:
            # Combine video and audio
            cmd = [
                'ffmpeg', '-y',
                '-i', self._current_video_path,
                '-i', self._current_audio_path,
                '-c:v', 'libx264',
                '-c:a', 'aac',
                '-shortest',
                output_path
            ]
        else:
            # No audio, just convert video
            cmd = [
                'ffmpeg', '-y',
                '-i', self._current_video_path,
                '-c:v', 'libx264',
                output_path
            ]

        try:
            subprocess.run(cmd, check=True, capture_output=True)

            # Clean up temporary files
            if os.path.exists(self._current_video_path):
                os.remove(self._current_video_path)
            if has_audio and os.path.exists(self._current_audio_path):
                os.remove(self._current_audio_path)

            logger.info(f"Combined video saved: {output_path}")
            return output_path

        except subprocess.CalledProcessError as e:
            logger.error(f"ffmpeg error: {e.stderr.decode() if e.stderr else str(e)}")
            # Return the video-only path as fallback
            return self._current_video_path

    def get_recording_status(self) -> dict:
        """Get current recording status.

        Returns:
            Dictionary with recording status info
        """
        return {
            "is_recording": self._is_recording,
            "video_frames": len(self._video_frames),
            "duration_seconds": len(self._video_frames) / self._video_fps if self._video_frames else 0,
            "output_path": self._current_output_path,
        }
