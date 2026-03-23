"""
Aiming and combat system.

Provides realistic aim tracking with human-like inaccuracy, spray
control / recoil compensation, headshot prioritisation, lead
calculation for moving targets, and distance-based accuracy scaling.
"""
from __future__ import annotations

import logging
import math
import random
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from utils.constants import RECOIL_PATTERNS, WEAPON_DAMAGE, FIRE_RATES, HEAD_OFFSET_Z
from utils.helpers import clamp, lerp, angle_between, normalize_angle


@dataclass
class AimTarget:
    """Represents an enemy player to aim at."""
    player_id: str
    position: Tuple[float, float, float]
    head_position: Tuple[float, float, float]
    velocity: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    health: int = 100
    visible: bool = True
    distance: float = 0.0
    last_seen: float = field(default_factory=time.monotonic)


@dataclass
class AimOutput:
    """Desired camera angles and fire state for one tick."""
    pitch: float = 0.0
    yaw: float = 0.0
    fire: bool = False
    burst_shots: int = 1


class AimController:
    """
    Computes realistic aim angles and fire decisions.

    Parameters
    ----------
    difficulty:
        Difficulty settings dict loaded from ``difficulty.json``.
    logger:
        Optional logger; a module-level one is used if *None*.
    """

    # Approximate head offset above the entity origin (in world units)
    # Canonical value lives in utils.constants.HEAD_OFFSET_Z

    def __init__(
        self,
        difficulty: dict,
        logger: Optional[logging.Logger] = None,
    ) -> None:
        self._diff = difficulty
        self._log = logger or logging.getLogger(__name__)
        self._rng = random.Random()

        self._accuracy: float = difficulty.get("aim_accuracy", 0.65)
        self._jitter: float = difficulty.get("aim_jitter", 1.2)
        self._reaction_ms: float = difficulty.get("reaction_time_ms", 250)

        # Spray-control state
        self._shot_count: int = 0
        self._last_shot_time: float = 0.0
        self._spray_reset_delay: float = 0.35   # seconds without firing → reset

        # Smooth aim state
        self._current_pitch: float = 0.0
        self._current_yaw: float = 0.0
        self._smooth_factor: float = lerp(0.55, 0.95, self._accuracy)

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def compute_aim(
        self,
        self_position: Tuple[float, float, float],
        target: AimTarget,
        weapon: str,
        tick_time: float = 0.016,
    ) -> AimOutput:
        """
        Return the aim output needed to engage *target* from
        *self_position* using *weapon*.
        """
        # Reset spray counter if we haven't fired recently
        now = time.monotonic()
        if now - self._last_shot_time > self._spray_reset_delay:
            self._shot_count = 0

        aim_pos = self._select_aim_point(target)
        ideal_pitch, ideal_yaw = angle_between(self_position, aim_pos)

        # Lead compensation for moving targets
        lead_pitch, lead_yaw = self._compute_lead(self_position, target, weapon)
        ideal_pitch += lead_pitch
        ideal_yaw += lead_yaw

        # Smooth camera movement (human-like interpolation)
        smooth_p, smooth_y = self._smooth_aim(ideal_pitch, ideal_yaw, tick_time)

        # Apply recoil compensation
        comp_p, comp_y = self._recoil_compensation(weapon)
        smooth_p += comp_p
        smooth_y += comp_y

        # Add jitter / human inaccuracy
        final_pitch = smooth_p + self._aim_noise()
        final_yaw = smooth_y + self._aim_noise()

        # Decide whether to fire
        angle_error = self._angle_error(final_pitch, final_yaw, ideal_pitch, ideal_yaw)
        should_fire = self._should_fire(target, weapon, angle_error)

        if should_fire:
            self._last_shot_time = now
            self._shot_count += 1

        return AimOutput(
            pitch=normalize_angle(final_pitch),
            yaw=normalize_angle(final_yaw),
            fire=should_fire,
            burst_shots=self._burst_count(weapon, target.distance),
        )

    def update_shot_count(self, shots_fired: int) -> None:
        """Notify the aim controller that *shots_fired* bullets were fired."""
        self._shot_count = shots_fired

    def reset_spray(self) -> None:
        """Manually reset the spray counter (e.g. when reloading)."""
        self._shot_count = 0

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _select_aim_point(self, target: AimTarget) -> Tuple[float, float, float]:
        """
        Choose between head and body based on distance and health.
        At close range or low health, prefer the head.
        """
        dist = target.distance
        head_prob = self._accuracy

        if dist < 300 or target.health < 50:
            head_prob = min(1.0, head_prob + 0.2)

        if self._rng.random() < head_prob:
            return target.head_position
        return target.position

    def _compute_lead(
        self,
        self_pos: Tuple[float, float, float],
        target: AimTarget,
        weapon: str,
    ) -> Tuple[float, float]:
        """
        Compute pitch/yaw correction to account for target velocity.
        """
        # Approximate projectile travel time (we assume hitscan for simplicity)
        dist = target.distance
        travel_s = dist / 15000.0  # fast hitscan approximation

        vx, vy, vz = target.velocity
        pred_pos = (
            target.position[0] + vx * travel_s,
            target.position[1] + vy * travel_s,
            target.position[2] + vz * travel_s,
        )
        ideal_base = angle_between(self_pos, target.position)
        ideal_lead = angle_between(self_pos, pred_pos)
        return (
            ideal_lead[0] - ideal_base[0],
            ideal_lead[1] - ideal_base[1],
        )

    def _smooth_aim(
        self, target_pitch: float, target_yaw: float, dt: float
    ) -> Tuple[float, float]:
        """Smoothly interpolate current angles toward target angles."""
        t = clamp(self._smooth_factor * dt * 60.0, 0.0, 1.0)
        dp = normalize_angle(target_pitch - self._current_pitch)
        dy = normalize_angle(target_yaw - self._current_yaw)
        self._current_pitch += dp * t
        self._current_yaw += dy * t
        return self._current_pitch, self._current_yaw

    def _recoil_compensation(self, weapon: str) -> Tuple[float, float]:
        """Return the pitch/yaw correction for the current shot index."""
        quality = self._diff.get("spray_control_quality", 0.55)
        pattern = RECOIL_PATTERNS.get(weapon, RECOIL_PATTERNS["default"])
        idx = min(self._shot_count, len(pattern) - 1)
        base_p, base_y = pattern[idx]
        # Scale compensation by quality (higher quality → more correction)
        return (-base_p * quality, -base_y * quality)

    def _aim_noise(self) -> float:
        """Return a small Gaussian jitter value."""
        return self._rng.gauss(0.0, self._jitter * (1.0 - self._accuracy * 0.5))

    def _should_fire(
        self, target: AimTarget, weapon: str, angle_error: float
    ) -> bool:
        """Decide whether to fire based on accuracy threshold."""
        if not target.visible:
            return False
        # Maximum acceptable aim error (degrees) before firing
        max_error = lerp(5.0, 1.5, self._accuracy)
        if weapon == "awp":
            max_error = lerp(3.0, 0.8, self._accuracy)
        return angle_error <= max_error

    @staticmethod
    def _angle_error(p1: float, y1: float, p2: float, y2: float) -> float:
        """Angular distance between two aim directions (degrees)."""
        dp = normalize_angle(p2 - p1)
        dy = normalize_angle(y2 - y1)
        return math.sqrt(dp * dp + dy * dy)

    def _burst_count(self, weapon: str, distance: float) -> int:
        """Number of shots to fire per engagement window."""
        if weapon == "awp":
            return 1
        if distance > 800:
            return self._rng.randint(1, 3)
        return self._rng.randint(3, 8)
