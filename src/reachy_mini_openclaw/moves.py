"""Movement system with sequential primary moves and additive secondary moves.

Design overview
- Primary moves (emotions, dances, goto, breathing) are mutually exclusive and run
  sequentially.
- Secondary moves (speech sway, face tracking) are additive offsets applied on top
  of the current primary pose.
- There is a single control point to the robot: `ReachyMini.set_target`.
- The control loop runs near 100 Hz and is phase-aligned via a monotonic clock.
- Idle behaviour starts an infinite `BreathingMove` after a short inactivity delay
  unless listening is active.

Threading model
- A dedicated worker thread owns all real-time state and issues `set_target`
  commands.
- Other threads communicate via a command queue (enqueue moves, mark activity,
  toggle listening).
- Secondary offset producers set pending values guarded by locks; the worker
  snaps them atomically.

Units and frames
- Secondary offsets are interpreted as metres for x/y/z and radians for
  roll/pitch/yaw in the world frame (unless noted by `compose_world_offset`).
- Antennas and `body_yaw` are in radians.
- Head pose composition uses `compose_world_offset(primary_head, secondary_head)`;
  the secondary offset must therefore be expressed in the world frame.

Safety
- Listening freezes antennas, then blends them back on unfreeze.
- Interpolations and blends are used to avoid jumps at all times.
- `set_target` errors are rate-limited in logs.

Based on the movement systems from:
- pollen-robotics/reachy_mini_conversation_app
- eoai-dev/moltbot_body
"""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from dataclasses import dataclass
from queue import Empty, Queue
from typing import Any, Dict, Optional, Tuple

import numpy as np
from numpy.typing import NDArray
from scipy.spatial.transform import Rotation as R
from reachy_mini import ReachyMini
from reachy_mini.motion.move import Move
from reachy_mini.utils import create_head_pose
from reachy_mini.utils.interpolation import compose_world_offset, linear_pose_interpolation

logger = logging.getLogger(__name__)

# Configuration constants
CONTROL_LOOP_FREQUENCY_HZ = 100.0  # Hz - Target frequency for the movement control loop

# Type definitions
FullBodyPose = Tuple[NDArray[np.float32], Tuple[float, float], float]  # (head_pose_4x4, antennas, body_yaw)
SpeechOffsets = Tuple[float, float, float, float, float, float]


@dataclass
class LoopFrequencyStats:
    """Track rolling loop frequency statistics.

    Attributes:
        mean: Running mean of loop frequency
        m2: Running sum of squared deviations (for variance)
        min_freq: Minimum observed frequency
        count: Number of samples
        last_freq: Most recent frequency
        potential_freq: Maximum achievable frequency (computation time only)
    """
    mean: float = 0.0
    m2: float = 0.0
    min_freq: float = float("inf")
    count: int = 0
    last_freq: float = 0.0
    potential_freq: float = 0.0

    def reset(self) -> None:
        """Reset accumulators while keeping the last potential frequency."""
        self.mean = 0.0
        self.m2 = 0.0
        self.min_freq = float("inf")
        self.count = 0


class BreathingMove(Move):
    """Continuous breathing animation for idle state."""
    
    def __init__(
        self,
        interpolation_start_pose: NDArray[np.float32],
        interpolation_start_antennas: Tuple[float, float],
        interpolation_start_body_yaw: float = 0.0,
        interpolation_duration: float = 1.0,
    ):
        """Initialize breathing move.

        Args:
            interpolation_start_pose: Current head pose to interpolate from
            interpolation_start_antennas: Current antenna positions
            interpolation_start_body_yaw: Current body yaw position
            interpolation_duration: Time to blend to neutral (seconds)
        """
        self.interpolation_start_pose = interpolation_start_pose
        self.interpolation_start_antennas = np.array(interpolation_start_antennas)
        self.interpolation_start_body_yaw = interpolation_start_body_yaw
        self.interpolation_duration = interpolation_duration

        # Target neutral pose - always use standard neutral (roll=0, pitch=0, yaw=0)
        # This prevents accumulated drift from being baked into the neutral pose
        self.neutral_head_pose = create_head_pose(0, 0, 0, 0, 0, 0, degrees=True)
        self.neutral_antennas = np.array([0.0, 0.0])
        self.neutral_body_yaw = 0.0  # Reset body yaw to neutral

        # Breathing parameters - subtle, natural breathing motion
        self.breathing_yaw_amplitude = np.deg2rad(10)  # 10 degrees left-right sway (visible but subtle)
        self.breathing_frequency = 0.15  # Hz (~6.7s per breath cycle)
        self.antenna_sway_amplitude = np.deg2rad(5)  # 5 degrees gentle sway
        self.antenna_frequency = 0.3  # Hz (~3.3s cycle)
        
    @property
    def duration(self) -> float:
        """Duration of the move (infinite for breathing)."""
        return float("inf")
        
    def evaluate(self, t: float) -> tuple:
        """Evaluate the breathing pose at time t."""
        if t < self.interpolation_duration:
            # Interpolate to neutral
            alpha = t / self.interpolation_duration
            head_pose = linear_pose_interpolation(
                self.interpolation_start_pose,
                self.neutral_head_pose,
                alpha
            )
            antennas = (1 - alpha) * self.interpolation_start_antennas + alpha * self.neutral_antennas
            antennas = antennas.astype(np.float64)
            # Interpolate body_yaw smoothly
            body_yaw = (1 - alpha) * self.interpolation_start_body_yaw + alpha * self.neutral_body_yaw
        else:
            # Breathing pattern - smooth sinusoidal motion
            breathing_t = t - self.interpolation_duration

            # Smooth breathing using sine wave - left-right sway (yaw)
            breath_phase = 2 * np.pi * self.breathing_frequency * breathing_t
            yaw_offset = self.breathing_yaw_amplitude * np.sin(breath_phase)

            # Create head pose with yaw rotation, keeping original position
            # Following official sequence.py example for rotation
            head_pose = self.neutral_head_pose.copy()
            euler_rot = np.array([0, 0, yaw_offset])  # yaw rotation around Z axis
            rot_mat = R.from_euler("xyz", euler_rot, degrees=False).as_matrix()
            head_pose[:3, :3] = rot_mat

            # Smooth antenna sway
            antenna_phase = 2 * np.pi * self.antenna_frequency * breathing_t
            antenna_sway = self.antenna_sway_amplitude * np.sin(antenna_phase)
            antennas = np.array([antenna_sway, antenna_sway], dtype=np.float64)

            # Keep body_yaw at neutral position
            body_yaw = self.neutral_body_yaw

        return (head_pose, antennas, body_yaw)


class DanceQueueMove(Move):
    """Wrapper for dance moves from reachy_mini_dances_library.
    
    This allows dance moves to work with the movement queue system.
    """
    
    def __init__(self, move_name: str):
        """Initialize a DanceQueueMove.
        
        Args:
            move_name: Name of the dance move from the library
        """
        from reachy_mini_dances_library.dance_move import DanceMove
        self.dance_move = DanceMove(move_name)
        self.move_name = move_name
        
    @property
    def duration(self) -> float:
        """Duration property required by Move interface."""
        return float(self.dance_move.duration)
        
    def evaluate(self, t: float) -> tuple:
        """Evaluate dance move at time t."""
        try:
            head_pose, antennas, body_yaw = self.dance_move.evaluate(t)
            
            # Convert to numpy array if antennas is tuple
            if isinstance(antennas, tuple):
                antennas = np.array([antennas[0], antennas[1]])
                
            return (head_pose, antennas, body_yaw)
        except Exception as e:
            logger.error(f"Error evaluating dance move '{self.move_name}' at t={t}: {e}")
            # Return neutral pose on error
            neutral_head_pose = create_head_pose(0, 0, 0, 0, 0, 0, degrees=True)
            return (neutral_head_pose, np.array([0.0, 0.0], dtype=np.float64), 0.0)


class EmotionQueueMove(Move):
    """Wrapper for emotion moves from pollen-robotics/reachy-mini-emotions-library.
    
    This allows pre-recorded emotion moves to work with the movement queue system.
    """
    
    def __init__(self, emotion_name: str, recorded_moves=None):
        """Initialize an EmotionQueueMove.
        
        Args:
            emotion_name: Name of the emotion to play
            recorded_moves: RecordedMoves instance (optional, will create if not provided)
        """
        if recorded_moves is None:
            from reachy_mini.motion.recorded_move import RecordedMoves
            recorded_moves = RecordedMoves("pollen-robotics/reachy-mini-emotions-library")
        
        self.emotion_move = recorded_moves.get(emotion_name)
        self.emotion_name = emotion_name
        
    @property
    def duration(self) -> float:
        """Duration property required by Move interface."""
        return float(self.emotion_move.duration)
        
    def evaluate(self, t: float) -> tuple:
        """Evaluate emotion move at time t."""
        try:
            head_pose, antennas, body_yaw = self.emotion_move.evaluate(t)
            
            # Convert to numpy array if antennas is tuple
            if isinstance(antennas, tuple):
                antennas = np.array([antennas[0], antennas[1]])
                
            return (head_pose, antennas, body_yaw)
        except Exception as e:
            logger.error(f"Error evaluating emotion '{self.emotion_name}' at t={t}: {e}")
            # Return neutral pose on error
            neutral_head_pose = create_head_pose(0, 0, 0, 0, 0, 0, degrees=True)
            return (neutral_head_pose, np.array([0.0, 0.0], dtype=np.float64), 0.0)


class GotoQueueMove(Move):
    """Wrapper for goto moves to work with the movement queue system.
    
    Provides smooth interpolation from start to target pose.
    """
    
    def __init__(
        self,
        target_head_pose: NDArray[np.float32],
        start_head_pose: NDArray[np.float32] | None = None,
        target_antennas: Tuple[float, float] = (0, 0),
        start_antennas: Tuple[float, float] | None = None,
        target_body_yaw: float = 0,
        start_body_yaw: float | None = None,
        duration: float = 1.0,
    ):
        """Initialize a GotoQueueMove.
        
        Args:
            target_head_pose: Target head pose
            start_head_pose: Starting head pose (uses neutral if None)
            target_antennas: Target antenna positions
            start_antennas: Starting antenna positions
            target_body_yaw: Target body yaw angle
            start_body_yaw: Starting body yaw angle
            duration: Move duration in seconds
        """
        self._duration = duration
        self.target_head_pose = target_head_pose
        self.start_head_pose = start_head_pose
        self.target_antennas = target_antennas
        self.start_antennas = start_antennas or (0, 0)
        self.target_body_yaw = target_body_yaw
        self.start_body_yaw = start_body_yaw or 0
        
    @property
    def duration(self) -> float:
        """Duration property required by Move interface."""
        return self._duration
        
    def evaluate(self, t: float) -> tuple:
        """Evaluate goto move at time t using linear interpolation."""
        try:
            # Clamp t to [0, 1] for interpolation
            t_clamped = max(0, min(1, t / self._duration))
            
            # Use start pose if available, otherwise neutral
            if self.start_head_pose is not None:
                start_pose = self.start_head_pose
            else:
                start_pose = create_head_pose(0, 0, 0, 0, 0, 0, degrees=True)
                
            # Interpolate head pose
            head_pose = linear_pose_interpolation(start_pose, self.target_head_pose, t_clamped)
            
            # Interpolate antennas - return as numpy array
            antennas = np.array(
                [
                    self.start_antennas[0] + (self.target_antennas[0] - self.start_antennas[0]) * t_clamped,
                    self.start_antennas[1] + (self.target_antennas[1] - self.start_antennas[1]) * t_clamped,
                ],
                dtype=np.float64,
            )
            
            # Interpolate body yaw
            body_yaw = self.start_body_yaw + (self.target_body_yaw - self.start_body_yaw) * t_clamped
            
            return (head_pose, antennas, body_yaw)
            
        except Exception as e:
            logger.error(f"Error evaluating goto move at t={t}: {e}")
            # Return target pose on error
            target_head_pose_f64 = self.target_head_pose.astype(np.float64)
            target_antennas_array = np.array([self.target_antennas[0], self.target_antennas[1]], dtype=np.float64)
            return (target_head_pose_f64, target_antennas_array, self.target_body_yaw)


class HeadLookMove(Move):
    """Move to look in a specific direction."""
    
    DIRECTIONS = {
        "left": (0, 0, 0, 0, 0, 30),      # yaw left
        "right": (0, 0, 0, 0, 0, -30),    # yaw right
        "up": (0, 0, 10, 0, 15, 0),       # pitch up, z up
        "down": (0, 0, -5, 0, -15, 0),    # pitch down, z down
        "front": (0, 0, 0, 0, 0, 0),      # neutral
    }
    
    def __init__(
        self,
        direction: str,
        start_pose: NDArray[np.float32],
        start_antennas: Tuple[float, float],
        duration: float = 1.0,
    ):
        """Initialize head look move.
        
        Args:
            direction: One of 'left', 'right', 'up', 'down', 'front'
            start_pose: Current head pose
            start_antennas: Current antenna positions
            duration: Move duration in seconds
        """
        self.direction = direction
        self.start_pose = start_pose
        self.start_antennas = np.array(start_antennas)
        self._duration = duration
        
        # Get target pose from direction
        params = self.DIRECTIONS.get(direction, self.DIRECTIONS["front"])
        self.target_pose = create_head_pose(
            x=params[0], y=params[1], z=params[2],
            roll=params[3], pitch=params[4], yaw=params[5],
            degrees=True, mm=True
        )
        self.target_antennas = np.array([0.0, 0.0])
        
    @property
    def duration(self) -> float:
        return self._duration
        
    def evaluate(self, t: float) -> tuple:
        """Evaluate pose at time t."""
        alpha = min(1.0, t / self._duration)
        # Smooth easing
        alpha = alpha * alpha * (3 - 2 * alpha)
        
        head_pose = linear_pose_interpolation(
            self.start_pose,
            self.target_pose,
            alpha
        )
        antennas = (1 - alpha) * self.start_antennas + alpha * self.target_antennas
        
        return (head_pose, antennas.astype(np.float64), 0.0)


def combine_full_body(primary: FullBodyPose, secondary: FullBodyPose) -> FullBodyPose:
    """Combine primary pose with secondary offsets."""
    primary_head, primary_ant, primary_yaw = primary
    secondary_head, secondary_ant, secondary_yaw = secondary
    
    combined_head = compose_world_offset(primary_head, secondary_head, reorthonormalize=True)
    combined_ant = (
        primary_ant[0] + secondary_ant[0],
        primary_ant[1] + secondary_ant[1],
    )
    combined_yaw = primary_yaw + secondary_yaw
    
    return (combined_head, combined_ant, combined_yaw)


def clone_pose(pose: FullBodyPose) -> FullBodyPose:
    """Deep copy a full body pose."""
    head, ant, yaw = pose
    return (head.copy(), (float(ant[0]), float(ant[1])), float(yaw))


@dataclass
class MovementState:
    """State for the movement system."""
    current_move: Optional[Move] = None
    move_start_time: Optional[float] = None
    last_activity_time: float = 0.0
    speech_offsets: SpeechOffsets = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    face_tracking_offsets: SpeechOffsets = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    thinking_offsets: SpeechOffsets = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    last_primary_pose: Optional[FullBodyPose] = None
    
    def update_activity(self) -> None:
        self.last_activity_time = time.monotonic()


class MovementManager:
    """Coordinate robot movements at 100Hz.
    
    This class manages:
    - Sequential primary moves (dances, emotions, head movements)
    - Additive secondary offsets (speech wobble, face tracking)
    - Automatic idle breathing animation
    - Thread-safe communication with other components
    
    Example:
        manager = MovementManager(robot)
        manager.start()
        
        # Queue a head movement
        manager.queue_move(HeadLookMove("left", ...))
        
        # Set speech offsets (called by HeadWobbler)
        manager.set_speech_offsets((0, 0, 0.01, 0.1, 0, 0))
        
        manager.stop()
    """
    
    def __init__(
        self,
        current_robot: ReachyMini,
        camera_worker: Any = None,
    ):
        """Initialize movement manager.

        Args:
            current_robot: Connected ReachyMini instance
            camera_worker: Optional camera worker for face tracking
        """
        self.current_robot = current_robot
        self.camera_worker = camera_worker

        # Single timing source for durations
        self._now = time.monotonic

        # Movement state
        self.state = MovementState()
        self.state.last_activity_time = self._now()
        neutral_pose = create_head_pose(0, 0, 0, 0, 0, 0, degrees=True)
        self.state.last_primary_pose = (neutral_pose, (0.0, 0.0), 0.0)

        # Move queue (primary moves)
        self.move_queue: deque[Move] = deque()

        # Configuration
        self.idle_inactivity_delay = 1.5  # seconds - wait longer before starting breathing
        self.target_frequency = CONTROL_LOOP_FREQUENCY_HZ
        self.target_period = 1.0 / self.target_frequency

        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._is_listening = False
        self._last_commanded_pose: FullBodyPose = clone_pose(self.state.last_primary_pose)
        self._listening_antennas: Tuple[float, float] = self._last_commanded_pose[1]
        self._antenna_unfreeze_blend = 1.0
        self._antenna_blend_duration = 0.4  # seconds to blend back after listening
        self._last_listening_blend_time = self._now()
        self._breathing_active = False  # true when breathing move is running or queued
        self._listening_debounce_s = 0.15
        self._last_listening_toggle_time = self._now()
        self._last_set_target_err = 0.0
        self._set_target_err_interval = 1.0  # seconds between error logs
        self._set_target_err_suppressed = 0

        # Cross-thread signalling
        self._command_queue: "Queue[Tuple[str, Any]]" = Queue()
        self._speech_offsets_lock = threading.Lock()
        self._pending_speech_offsets: SpeechOffsets = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
        self._speech_offsets_dirty = False

        self._shared_state_lock = threading.Lock()
        self._shared_last_activity_time = self.state.last_activity_time
        self._shared_is_listening = self._is_listening
        self._status_lock = threading.Lock()
        self._freq_stats = LoopFrequencyStats()
        self._freq_snapshot = LoopFrequencyStats()

        # Processing/thinking animation state
        self._processing = False
        self._processing_start_time = 0.0
        self._thinking_amplitude = 0.0  # 0..1 envelope for smooth fade in/out
        self._thinking_antenna_offsets: Tuple[float, float] = (0.0, 0.0)
        
    def queue_move(self, move: Move) -> None:
        """Queue a primary move. Thread-safe."""
        self._command_queue.put(("queue_move", move))
        
    def clear_move_queue(self) -> None:
        """Clear all queued moves. Thread-safe."""
        self._command_queue.put(("clear_queue", None))
        
    def set_speech_offsets(self, offsets: SpeechOffsets) -> None:
        """Update speech-induced secondary offsets (x, y, z, roll, pitch, yaw).

        Offsets are interpreted as metres for translation and radians for
        rotation in the world frame. Thread-safe via a pending snapshot.
        """
        with self._speech_offsets_lock:
            self._pending_speech_offsets = offsets
            self._speech_offsets_dirty = True

    def set_moving_state(self, duration: float) -> None:
        """Mark the robot as actively moving for the provided duration.

        Legacy hook used by goto helpers to keep inactivity and breathing logic
        aware of manual motions. Thread-safe via the command queue.
        """
        self._command_queue.put(("set_moving_state", duration))

    def set_listening(self, listening: bool) -> None:
        """Enable or disable listening mode without touching shared state directly.

        While listening:
        - Antenna positions are frozen at the last commanded values.
        - Blending is reset so that upon unfreezing the antennas return smoothly.
        - Idle breathing is suppressed.

        Thread-safe: the change is posted to the worker command queue.
        """
        with self._shared_state_lock:
            if self._shared_is_listening == listening:
                return
        self._command_queue.put(("set_listening", listening))
        
    def set_processing(self, processing: bool) -> None:
        """Set processing state (triggers thinking animation). Thread-safe.
        
        When True, the robot shows a continuous 'thinking' animation as
        secondary offsets -- gentle head sway and asymmetric antenna scanning.
        Face tracking continues underneath since this is additive.
        """
        self._command_queue.put(("set_processing", processing))
        
    def is_idle(self) -> bool:
        """Return True when the robot has been inactive longer than the idle delay."""
        with self._shared_state_lock:
            last_activity = self._shared_last_activity_time
            listening = self._shared_is_listening

        if listening:
            return False

        return self._now() - last_activity >= self.idle_inactivity_delay
            
    def _poll_signals(self, current_time: float) -> None:
        """Apply queued commands and pending offset updates."""
        self._apply_pending_offsets()

        while True:
            try:
                command, payload = self._command_queue.get_nowait()
            except Empty:
                break
            self._handle_command(command, payload, current_time)

    def _apply_pending_offsets(self) -> None:
        """Apply the most recent speech offset updates."""
        speech_offsets: SpeechOffsets | None = None
        with self._speech_offsets_lock:
            if self._speech_offsets_dirty:
                speech_offsets = self._pending_speech_offsets
                self._speech_offsets_dirty = False

        if speech_offsets is not None:
            self.state.speech_offsets = speech_offsets
            self.state.update_activity()
            
    def _update_face_tracking(self, current_time: float) -> None:
        """Get face tracking offsets from camera worker thread."""
        if self.camera_worker is not None:
            offsets = self.camera_worker.get_face_tracking_offsets()
            self.state.face_tracking_offsets = offsets
        else:
            # No camera worker, use neutral offsets
            self.state.face_tracking_offsets = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
            
    def _update_thinking_offsets(self, current_time: float) -> None:
        """Compute thinking animation as secondary offsets.
        
        Produces a gentle head sway (yaw drift, slight upward pitch, z bob)
        and asymmetric antenna scanning pattern. The amplitude envelope
        smoothly ramps up over 0.5s and decays over 0.5s for organic feel.
        """
        # Update amplitude envelope
        if self._processing:
            # Ramp up over 0.5s
            elapsed = current_time - self._processing_start_time
            self._thinking_amplitude = min(1.0, elapsed / 0.5)
        elif self._thinking_amplitude > 0:
            # Smooth decay at 2.0/s (full decay in 0.5s)
            self._thinking_amplitude = max(
                0.0, self._thinking_amplitude - 2.0 * self.target_period
            )
        
        # If fully decayed, zero everything and bail
        if self._thinking_amplitude < 0.001:
            self._thinking_amplitude = 0.0
            self.state.thinking_offsets = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
            self._thinking_antenna_offsets = (0.0, 0.0)
            return
        
        amp = self._thinking_amplitude
        t = current_time - self._processing_start_time
        
        # Head offsets (radians / metres -- degrees=False, mm=False)
        # Slow yaw drift: ±12° at 0.15 Hz
        yaw = amp * np.deg2rad(12) * np.sin(2 * np.pi * 0.15 * t)
        # Slight upward pitch: 6° base + 3° oscillation at 0.2 Hz
        pitch = amp * (np.deg2rad(6) + np.deg2rad(3) * np.sin(2 * np.pi * 0.2 * t))
        # Gentle z bob: 3 mm at 0.12 Hz
        z = amp * 0.003 * np.sin(2 * np.pi * 0.12 * t)
        
        self.state.thinking_offsets = (0.0, 0.0, z, 0.0, pitch, yaw)
        
        # Antenna offsets: asymmetric scan (phase offset creates "searching" feel)
        # ±20° at 0.4 Hz, right antenna lags left by ~70° of phase
        left_ant = amp * np.deg2rad(20) * np.sin(2 * np.pi * 0.4 * t)
        right_ant = amp * np.deg2rad(20) * np.sin(2 * np.pi * 0.4 * t + 1.2)
        self._thinking_antenna_offsets = (left_ant, right_ant)
        
    def _handle_command(self, command: str, payload: Any, current_time: float) -> None:
        """Handle a single cross-thread command."""
        if command == "queue_move":
            if isinstance(payload, Move):
                self.move_queue.append(payload)
                self.state.update_activity()
                duration = getattr(payload, "duration", None)
                if duration is not None:
                    try:
                        duration_str = f"{float(duration):.2f}"
                    except (TypeError, ValueError):
                        duration_str = str(duration)
                else:
                    duration_str = "?"
                logger.debug(
                    "Queued move with duration %ss, queue size: %s",
                    duration_str,
                    len(self.move_queue),
                )
            else:
                logger.warning("Ignored queue_move command with invalid payload: %s", payload)
        elif command == "clear_queue":
            self.move_queue.clear()
            self.state.current_move = None
            self.state.move_start_time = None
            self._breathing_active = False
            logger.info("Cleared move queue and stopped current move")
        elif command == "set_moving_state":
            try:
                duration = float(payload)
            except (TypeError, ValueError):
                logger.warning("Invalid moving state duration: %s", payload)
                return
            self.state.update_activity()
        elif command == "mark_activity":
            self.state.update_activity()
        elif command == "set_listening":
            desired_state = bool(payload)
            now = self._now()
            if now - self._last_listening_toggle_time < self._listening_debounce_s:
                return
            self._last_listening_toggle_time = now

            if self._is_listening == desired_state:
                return

            self._is_listening = desired_state
            self._last_listening_blend_time = now
            if desired_state:
                # Freeze: snapshot current commanded antennas and reset blend
                self._listening_antennas = (
                    float(self._last_commanded_pose[1][0]),
                    float(self._last_commanded_pose[1][1]),
                )
                self._antenna_unfreeze_blend = 0.0
            else:
                # Unfreeze: restart blending from frozen pose
                self._antenna_unfreeze_blend = 0.0
            # Note: Don't call update_activity() here to avoid VAD affecting breathing animation
        elif command == "set_processing":
            desired = bool(payload)
            if desired and not self._processing:
                self._processing = True
                self._processing_start_time = self._now()
                # Interrupt breathing so thinking animation is clean
                if self._breathing_active and isinstance(self.state.current_move, BreathingMove):
                    self.state.current_move = None
                    self.state.move_start_time = None
                    self._breathing_active = False
                self.state.update_activity()
                logger.debug("Processing started - thinking animation active")
            elif not desired and self._processing:
                self._processing = False
                # Amplitude will decay smoothly in _update_thinking_offsets
                self.state.update_activity()
                logger.debug("Processing ended - thinking animation decaying")
        else:
            logger.warning("Unknown command received by MovementManager: %s", command)
                
    def _manage_move_queue(self, current_time: float) -> None:
        """Advance the move queue."""
        # Check if current move is done
        if self.state.current_move is not None and self.state.move_start_time is not None:
            elapsed = current_time - self.state.move_start_time
            if elapsed >= self.state.current_move.duration:
                self.state.current_move = None
                self.state.move_start_time = None
                
        # Start next move if available
        if self.state.current_move is None and self.move_queue:
            self.state.current_move = self.move_queue.popleft()
            self.state.move_start_time = current_time
            self._breathing_active = isinstance(self.state.current_move, BreathingMove)
            logger.debug("Starting move with duration: %s", self.state.current_move.duration)

    def _manage_breathing(self, current_time: float) -> None:
        """Start breathing when idle."""
        # Log breathing state periodically for debugging (every ~30 seconds)
        if not hasattr(self, '_breathing_log_counter'):
            self._breathing_log_counter = 0
        self._breathing_log_counter += 1
        if self._breathing_log_counter % 3000 == 0:  # ~30 seconds at 100Hz
            idle_for = current_time - self.state.last_activity_time
            logger.info(
                "Breathing state: active=%s, listening=%s, processing=%s, "
                "has_move=%s, queue_size=%s, idle_for=%.1fs",
                self._breathing_active,
                self._is_listening,
                self._processing,
                self.state.current_move is not None,
                len(self.move_queue),
                idle_for
            )

        if (
            self.state.current_move is None
            and not self.move_queue
            and not self._breathing_active
            and not self._processing
        ):
            idle_for = current_time - self.state.last_activity_time
            if idle_for >= self.idle_inactivity_delay:
                try:
                    # Get current pose directly from robot to avoid accumulated breathing offset
                    # Using last_primary_pose would accumulate yaw offset over multiple breathing sessions
                    current_head = self.current_robot.get_current_head_pose()
                    current_joints, current_ant = self.current_robot.get_current_joint_positions()
                    current_body_yaw = current_joints[0]

                    breathing = BreathingMove(
                        interpolation_start_pose=current_head,
                        interpolation_start_antennas=current_ant,
                        interpolation_start_body_yaw=current_body_yaw,
                        interpolation_duration=1.0,  # Smooth transition to neutral breathing
                    )
                    self.move_queue.append(breathing)
                    self._breathing_active = True
                    self.state.update_activity()
                    logger.info("Started breathing after %.1fs idle", idle_for)
                except Exception as e:
                    logger.error("Failed to start breathing: %s", e)
                    
        # Stop breathing if new moves queued
        if isinstance(self.state.current_move, BreathingMove) and self.move_queue:
            self.state.current_move = None
            self.state.move_start_time = None
            self._breathing_active = False
            
    def _get_primary_pose(self, current_time: float) -> FullBodyPose:
        """Get current primary pose from move or last pose."""
        if self.state.current_move is not None and self.state.move_start_time is not None:
            t = current_time - self.state.move_start_time
            head, antennas, body_yaw = self.state.current_move.evaluate(t)
            
            if head is None:
                head = create_head_pose(0, 0, 0, 0, 0, 0, degrees=True)
            if antennas is None:
                antennas = np.array([0.0, 0.0])
            if body_yaw is None:
                body_yaw = 0.0
                
            pose = (head.copy(), (float(antennas[0]), float(antennas[1])), float(body_yaw))
            self.state.last_primary_pose = clone_pose(pose)
            return pose
            
        if self.state.last_primary_pose is not None:
            return clone_pose(self.state.last_primary_pose)
            
        neutral = create_head_pose(0, 0, 0, 0, 0, 0, degrees=True)
        return (neutral, (0.0, 0.0), 0.0)
        
    def _get_secondary_pose(self) -> FullBodyPose:
        """Get secondary offsets (speech + face tracking + thinking)."""
        offsets = [
            self.state.speech_offsets[i]
            + self.state.face_tracking_offsets[i]
            + self.state.thinking_offsets[i]
            for i in range(6)
        ]
        
        secondary_head = create_head_pose(
            x=offsets[0], y=offsets[1], z=offsets[2],
            roll=offsets[3], pitch=offsets[4], yaw=offsets[5],
            degrees=False, mm=False
        )
        return (secondary_head, self._thinking_antenna_offsets, 0.0)
        
    def _compose_pose(self, current_time: float) -> FullBodyPose:
        """Compose final pose from primary and secondary."""
        primary = self._get_primary_pose(current_time)
        secondary = self._get_secondary_pose()
        return combine_full_body(primary, secondary)
        
    def _blend_antennas(self, target: Tuple[float, float]) -> Tuple[float, float]:
        """Blend antennas with listening freeze state."""
        if self._is_listening:
            return self._listening_antennas
            
        # Blend back from freeze
        blend = min(1.0, self._antenna_unfreeze_blend + self.target_period / self._antenna_blend_duration)
        self._antenna_unfreeze_blend = blend
        
        return (
            self._listening_antennas[0] * (1 - blend) + target[0] * blend,
            self._listening_antennas[1] * (1 - blend) + target[1] * blend,
        )
        
    def _issue_command(self, head: NDArray, antennas: Tuple[float, float], body_yaw: float) -> None:
        """Send the fused pose to the robot with throttled error logging."""
        try:
            self.current_robot.set_target(head=head, antennas=antennas, body_yaw=body_yaw)
        except Exception as e:
            now = self._now()
            if now - self._last_set_target_err >= self._set_target_err_interval:
                msg = f"Failed to set robot target: {e}"
                if self._set_target_err_suppressed:
                    msg += f" (suppressed {self._set_target_err_suppressed} repeats)"
                    self._set_target_err_suppressed = 0
                logger.error(msg)
                self._last_set_target_err = now
            else:
                self._set_target_err_suppressed += 1
        else:
            with self._status_lock:
                self._last_commanded_pose = clone_pose((head, antennas, body_yaw))
            
    def _publish_shared_state(self) -> None:
        """Expose idle-related state for external threads."""
        with self._shared_state_lock:
            self._shared_last_activity_time = self.state.last_activity_time
            self._shared_is_listening = self._is_listening
            
    def _update_frequency_stats(
        self, loop_start: float, prev_loop_start: float, stats: LoopFrequencyStats,
    ) -> LoopFrequencyStats:
        """Update frequency statistics based on the current loop start time."""
        period = loop_start - prev_loop_start
        if period > 0:
            stats.last_freq = 1.0 / period
            stats.count += 1
            delta = stats.last_freq - stats.mean
            stats.mean += delta / stats.count
            stats.m2 += delta * (stats.last_freq - stats.mean)
            stats.min_freq = min(stats.min_freq, stats.last_freq)
        return stats

    def _schedule_next_tick(self, loop_start: float, stats: LoopFrequencyStats) -> Tuple[float, LoopFrequencyStats]:
        """Compute sleep time to maintain target frequency and update potential freq."""
        computation_time = self._now() - loop_start
        stats.potential_freq = 1.0 / computation_time if computation_time > 0 else float("inf")
        sleep_time = max(0.0, self.target_period - computation_time)
        return sleep_time, stats

    def _record_frequency_snapshot(self, stats: LoopFrequencyStats) -> None:
        """Store a thread-safe snapshot of current frequency statistics."""
        with self._status_lock:
            self._freq_snapshot = LoopFrequencyStats(
                mean=stats.mean,
                m2=stats.m2,
                min_freq=stats.min_freq,
                count=stats.count,
                last_freq=stats.last_freq,
                potential_freq=stats.potential_freq,
            )

    def _maybe_log_frequency(self, loop_count: int, print_interval_loops: int, stats: LoopFrequencyStats) -> None:
        """Emit frequency telemetry when enough loops have elapsed."""
        if loop_count % print_interval_loops != 0 or stats.count == 0:
            return

        variance = stats.m2 / stats.count if stats.count > 0 else 0.0
        lowest = stats.min_freq if stats.min_freq != float("inf") else 0.0
        logger.debug(
            "Loop freq - avg: %.2fHz, variance: %.4f, min: %.2fHz, last: %.2fHz, potential: %.2fHz, target: %.1fHz",
            stats.mean,
            variance,
            lowest,
            stats.last_freq,
            stats.potential_freq,
            self.target_frequency,
        )
        stats.reset()

    def start(self) -> None:
        """Start the control loop thread."""
        if self._thread is not None and self._thread.is_alive():
            logger.warning("MovementManager already running")
            return

        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        logger.info("MovementManager started")
        
    def stop(self) -> None:
        """Stop the control loop and reset to neutral."""
        if self._thread is None or not self._thread.is_alive():
            return
            
        logger.info("Stopping MovementManager...")
        self.clear_move_queue()
        
        self._stop_event.set()
        self._thread.join(timeout=2.0)
        self._thread = None
        
        # Reset to neutral
        try:
            neutral = create_head_pose(0, 0, 0, 0, 0, 0, degrees=True)
            self.current_robot.goto_target(
                head=neutral,
                antennas=[0.0, 0.0],
                duration=2.0,
                body_yaw=0.0,
            )
            logger.info("Reset to neutral position")
        except Exception as e:
            logger.error("Failed to reset: %s", e)
            
    def _run_loop(self) -> None:
        """Main control loop at 100Hz."""
        logger.debug("Starting 100Hz control loop")

        loop_count = 0
        prev_loop_start = self._now()
        print_interval_loops = max(1, int(self.target_frequency * 2))
        freq_stats = self._freq_stats

        while not self._stop_event.is_set():
            loop_start = self._now()
            loop_count += 1

            if loop_count > 1:
                freq_stats = self._update_frequency_stats(loop_start, prev_loop_start, freq_stats)
            prev_loop_start = loop_start

            # 1) Poll external commands and apply pending offsets (atomic snapshot)
            self._poll_signals(loop_start)

            # 2) Manage the primary move queue (start new move, end finished move, breathing)
            self._manage_move_queue(loop_start)
            self._manage_breathing(loop_start)

            # 3) Update vision-based secondary offsets
            self._update_face_tracking(loop_start)

            # 4) Update thinking animation offsets
            self._update_thinking_offsets(loop_start)

            # 5) Build primary and secondary full-body poses, then fuse them
            head, antennas, body_yaw = self._compose_pose(loop_start)

            # 6) Apply listening antenna freeze or blend-back
            antennas = self._blend_antennas(antennas)

            # 7) Single set_target call - the only control point
            self._issue_command(head, antennas, body_yaw)

            # 8) Adaptive sleep to align to next tick, then publish shared state
            sleep_time, freq_stats = self._schedule_next_tick(loop_start, freq_stats)
            self._publish_shared_state()
            self._record_frequency_snapshot(freq_stats)

            # 9) Periodic telemetry on loop frequency
            self._maybe_log_frequency(loop_count, print_interval_loops, freq_stats)

            if sleep_time > 0:
                time.sleep(sleep_time)

        logger.debug("Control loop stopped")
        
    def get_status(self) -> Dict[str, Any]:
        """Return a lightweight status snapshot for observability."""
        with self._status_lock:
            pose_snapshot = clone_pose(self._last_commanded_pose)
            freq_snapshot = LoopFrequencyStats(
                mean=self._freq_snapshot.mean,
                m2=self._freq_snapshot.m2,
                min_freq=self._freq_snapshot.min_freq,
                count=self._freq_snapshot.count,
                last_freq=self._freq_snapshot.last_freq,
                potential_freq=self._freq_snapshot.potential_freq,
            )

        head_matrix = pose_snapshot[0].tolist() if pose_snapshot else None
        antennas = pose_snapshot[1] if pose_snapshot else None
        body_yaw = pose_snapshot[2] if pose_snapshot else None

        return {
            "queue_size": len(self.move_queue),
            "is_listening": self._is_listening,
            "breathing_active": self._breathing_active,
            "processing": self._processing,
            "thinking_amplitude": round(self._thinking_amplitude, 3),
            "last_commanded_pose": {
                "head": head_matrix,
                "antennas": antennas,
                "body_yaw": body_yaw,
            },
            "loop_frequency": {
                "last": freq_snapshot.last_freq,
                "mean": freq_snapshot.mean,
                "min": freq_snapshot.min_freq,
                "potential": freq_snapshot.potential_freq,
                "samples": freq_snapshot.count,
            },
        }
