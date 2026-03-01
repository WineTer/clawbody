"""Audio analysis for speech-driven head movements.

This module provides real-time audio analysis including:
- Voice Activity Detection (VAD)
- Envelope following with attack/release
- Multi-axis sway oscillators for natural head motion
- Loudness-based amplitude modulation

Based on the speech animation system from:
- pollen-robotics/reachy_mini_conversation_app

Design:
- Processes audio in hops (50ms) for real-time performance
- Uses VAD hysteresis to detect speech vs silence
- Generates smooth envelope with attack/release smoothing
- Produces 6-DOF sway offsets synchronized to speech rhythm
"""

from __future__ import annotations
import math
from typing import Any, Dict, List
from itertools import islice
from collections import deque

import numpy as np
from numpy.typing import NDArray


# Tunable parameters
SR = 16_000  # Internal sample rate
FRAME_MS = 20  # Frame size for VAD computation
HOP_MS = 50  # Hop size between updates

# Sway master amplitude
SWAY_MASTER = 1.5

# Sensitivity offset (dB)
SENS_DB_OFFSET = +4.0

# VAD thresholds (dB)
VAD_DB_ON = -35.0
VAD_DB_OFF = -45.0
VAD_ATTACK_MS = 40
VAD_RELEASE_MS = 250

# Envelope following gain
ENV_FOLLOW_GAIN = 0.65

# Sway oscillators - frequency (Hz) and amplitude
SWAY_F_PITCH = 2.2
SWAY_A_PITCH_DEG = 4.5
SWAY_F_YAW = 0.6
SWAY_A_YAW_DEG = 7.5
SWAY_F_ROLL = 1.3
SWAY_A_ROLL_DEG = 2.25
SWAY_F_X = 0.35
SWAY_A_X_MM = 4.5
SWAY_F_Y = 0.45
SWAY_A_Y_MM = 3.75
SWAY_F_Z = 0.25
SWAY_A_Z_MM = 2.25

# Loudness mapping
SWAY_DB_LOW = -46.0
SWAY_DB_HIGH = -18.0
LOUDNESS_GAMMA = 0.9
SWAY_ATTACK_MS = 50
SWAY_RELEASE_MS = 250

# Derived constants
FRAME = int(SR * FRAME_MS / 1000)
HOP = int(SR * HOP_MS / 1000)
ATTACK_FR = max(1, int(VAD_ATTACK_MS / HOP_MS))
RELEASE_FR = max(1, int(VAD_RELEASE_MS / HOP_MS))
SWAY_ATTACK_FR = max(1, int(SWAY_ATTACK_MS / HOP_MS))
SWAY_RELEASE_FR = max(1, int(SWAY_RELEASE_MS / HOP_MS))


def _rms_dbfs(x: NDArray[np.float32]) -> float:
    """Compute Root-Mean-Square in dBFS for float32 mono array in [-1,1].

    Numerically stable RMS to avoid overflow with large signals.
    """
    x = x.astype(np.float32, copy=False)
    rms = np.sqrt(np.mean(x * x, dtype=np.float32) + 1e-12, dtype=np.float32)
    return float(20.0 * math.log10(float(rms) + 1e-12))


def _loudness_gain(db: float, offset: float = SENS_DB_OFFSET) -> float:
    """Normalize dB into [0,1] with gamma curve; clipped to [0,1].

    This maps audio level to a loudness value that feels natural.
    """
    t = (db + offset - SWAY_DB_LOW) / (SWAY_DB_HIGH - SWAY_DB_LOW)
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    return t**LOUDNESS_GAMMA if LOUDNESS_GAMMA != 1.0 else t


def _to_float32_mono(x: NDArray[Any]) -> NDArray[np.float32]:
    """Convert arbitrary PCM array to float32 mono in [-1,1].

    Accepts various shapes: (N,), (1,N), (N,1), (C,N), (N,C).
    Automatically detects and handles multi-channel audio.
    """
    a = np.asarray(x)
    if a.ndim == 0:
        return np.zeros(0, dtype=np.float32)

    # If 2D, decide which axis is channels (prefer small first dim)
    if a.ndim == 2:
        # e.g., (channels, samples) if channels is small (<=8)
        if a.shape[0] <= 8 and a.shape[0] <= a.shape[1]:
            a = np.mean(a, axis=0)
        else:
            a = np.mean(a, axis=1)
    elif a.ndim > 2:
        a = np.mean(a.reshape(a.shape[0], -1), axis=0)

    # Now 1D, cast/scale
    if np.issubdtype(a.dtype, np.floating):
        return a.astype(np.float32, copy=False)
    # integer PCM - normalize to [-1, 1]
    info = np.iinfo(a.dtype)
    scale = float(max(-info.min, info.max))
    return a.astype(np.float32) / (scale if scale != 0.0 else 1.0)


def _resample_linear(x: NDArray[np.float32], sr_in: int, sr_out: int) -> NDArray[np.float32]:
    """Lightweight linear resampler for short buffers.

    Uses numpy interpolation for efficient resampling.
    """
    if sr_in == sr_out or x.size == 0:
        return x
    # guard tiny sizes
    n_out = int(round(x.size * sr_out / sr_in))
    if n_out <= 1:
        return np.zeros(0, dtype=np.float32)
    t_in = np.linspace(0.0, 1.0, num=x.size, dtype=np.float32, endpoint=True)
    t_out = np.linspace(0.0, 1.0, num=n_out, dtype=np.float32, endpoint=True)
    return np.interp(t_out, t_in, x).astype(np.float32, copy=False)


class SwayRollRT:
    """Real-time sway analysis for speech-driven head movements.

    This class takes incoming audio chunks and produces per-hop sway outputs
    that can be used to drive robot head movements synchronized with speech.

    Features:
    - Voice Activity Detection (VAD) with hysteresis
    - Envelope following with smooth attack/release
    - 6-DOF sway oscillators (pitch, yaw, roll, x, y, z)
    - Loudness-based amplitude modulation

    Usage:
        rt = SwayRollRT()
        results = rt.feed(pcm_int16_or_float, sample_rate)
        for r in results:
            # r contains: pitch_rad, yaw_rad, roll_rad, x_mm, y_mm, z_mm
            apply_head_offsets(r['pitch_rad'], r['yaw_rad'], r['roll_rad'],
                             r['x_mm']/1000, r['y_mm']/1000, r['z_mm']/1000)
    """

    def __init__(self, rng_seed: int = 7):
        """Initialize state with random phase offsets for natural movement.

        Args:
            rng_seed: Seed for random number generator (deterministic phases)
        """
        self._seed = int(rng_seed)
        # Sliding window for VAD/envelope computation
        self.samples: deque[float] = deque(maxlen=10 * SR)
        # Carry buffer for resampling/hop alignment
        self.carry: NDArray[np.float32] = np.zeros(0, dtype=np.float32)

        # VAD state with hysteresis
        self.vad_on = False
        self.vad_above = 0
        self.vad_below = 0

        # Envelope following state
        self.sway_env = 0.0
        self.sway_up = 0
        self.sway_down = 0

        # Random phase offsets for each oscillator (creates variety)
        rng = np.random.default_rng(self._seed)
        self.phase_pitch = float(rng.random() * 2 * math.pi)
        self.phase_yaw = float(rng.random() * 2 * math.pi)
        self.phase_roll = float(rng.random() * 2 * math.pi)
        self.phase_x = float(rng.random() * 2 * math.pi)
        self.phase_y = float(rng.random() * 2 * math.pi)
        self.phase_z = float(rng.random() * 2 * math.pi)
        self.t = 0.0

    def reset(self) -> None:
        """Reset state (VAD/env/buffers/time) but keep initial phases/seed.

        Call this when starting a new speech segment or interrupting playback.
        """
        self.samples.clear()
        self.carry = np.zeros(0, dtype=np.float32)
        self.vad_on = False
        self.vad_above = 0
        self.vad_below = 0
        self.sway_env = 0.0
        self.sway_up = 0
        self.sway_down = 0
        self.t = 0.0

    def feed(self, pcm: NDArray[Any], sr: int | None) -> List[Dict[str, float]]:
        """Stream in PCM chunk. Returns a list of sway dicts, one per hop (HOP_MS).

        Args:
            pcm: np.ndarray, shape (N,) or (C,N)/(N,C); int or float PCM data
            sr: Sample rate of `pcm` (None -> assume default SR)

        Returns:
            List of sway dictionaries, one per 50ms hop. Each dict contains:
            - pitch_rad, yaw_rad, roll_rad: Rotation in radians
            - pitch_deg, yaw_deg, roll_deg: Rotation in degrees
            - x_mm, y_mm, z_mm: Translation in millimeters
        """
        sr_in = SR if sr is None else int(sr)
        x = _to_float32_mono(pcm)
        if x.size == 0:
            return []
        if sr_in != SR:
            x = _resample_linear(x, sr_in, SR)
            if x.size == 0:
                return []

        # Append to carry and consume fixed HOP chunks
        if self.carry.size:
            self.carry = np.concatenate([self.carry, x])
        else:
            self.carry = x

        out: List[Dict[str, float]] = []

        while self.carry.size >= HOP:
            hop = self.carry[:HOP]
            remaining: NDArray[np.float32] = self.carry[HOP:]
            self.carry = remaining

            # Keep sliding window for VAD/env computation
            self.samples.extend(hop.tolist())
            if len(self.samples) < FRAME:
                self.t += HOP_MS / 1000.0
                continue

            # Get current frame for analysis
            frame = np.fromiter(
                islice(self.samples, len(self.samples) - FRAME, len(self.samples)),
                dtype=np.float32,
                count=FRAME,
            )
            db = _rms_dbfs(frame)

            # VAD with hysteresis + attack/release smoothing
            if db >= VAD_DB_ON:
                self.vad_above += 1
                self.vad_below = 0
                if not self.vad_on and self.vad_above >= ATTACK_FR:
                    self.vad_on = True
            elif db <= VAD_DB_OFF:
                self.vad_below += 1
                self.vad_above = 0
                if self.vad_on and self.vad_below >= RELEASE_FR:
                    self.vad_on = False

            # Envelope following with attack/release
            if self.vad_on:
                self.sway_up = min(SWAY_ATTACK_FR, self.sway_up + 1)
                self.sway_down = 0
            else:
                self.sway_down = min(SWAY_RELEASE_FR, self.sway_down + 1)
                self.sway_up = 0

            up = self.sway_up / SWAY_ATTACK_FR
            down = 1.0 - (self.sway_down / SWAY_RELEASE_FR)
            target = up if self.vad_on else down
            self.sway_env += ENV_FOLLOW_GAIN * (target - self.sway_env)
            # Clamp to [0, 1]
            if self.sway_env < 0.0:
                self.sway_env = 0.0
            elif self.sway_env > 1.0:
                self.sway_env = 1.0

            # Compute loudness from dB
            loud = _loudness_gain(db) * SWAY_MASTER
            env = self.sway_env
            self.t += HOP_MS / 1000.0

            # Generate oscillators for each DOF
            pitch = (
                math.radians(SWAY_A_PITCH_DEG)
                * loud
                * env
                * math.sin(2 * math.pi * SWAY_F_PITCH * self.t + self.phase_pitch)
            )
            yaw = (
                math.radians(SWAY_A_YAW_DEG)
                * loud
                * env
                * math.sin(2 * math.pi * SWAY_F_YAW * self.t + self.phase_yaw)
            )
            roll = (
                math.radians(SWAY_A_ROLL_DEG)
                * loud
                * env
                * math.sin(2 * math.pi * SWAY_F_ROLL * self.t + self.phase_roll)
            )
            x_mm = SWAY_A_X_MM * loud * env * math.sin(2 * math.pi * SWAY_F_X * self.t + self.phase_x)
            y_mm = SWAY_A_Y_MM * loud * env * math.sin(2 * math.pi * SWAY_F_Y * self.t + self.phase_y)
            z_mm = SWAY_A_Z_MM * loud * env * math.sin(2 * math.pi * SWAY_F_Z * self.t + self.phase_z)

            out.append(
                {
                    "pitch_rad": pitch,
                    "yaw_rad": yaw,
                    "roll_rad": roll,
                    "pitch_deg": math.degrees(pitch),
                    "yaw_deg": math.degrees(yaw),
                    "roll_deg": math.degrees(roll),
                    "x_mm": x_mm,
                    "y_mm": y_mm,
                    "z_mm": z_mm,
                },
            )

        return out
