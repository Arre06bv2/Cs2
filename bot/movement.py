"""
Movement system: strafing, bunny-hopping, crouching, peeking, etc.
All movement commands are expressed as input-state objects that the
BotController translates into actual game inputs.
"""
from __future__ import annotations

import logging
import math
import random
import time
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import List, Optional, Tuple

from utils.helpers import clamp, lerp, distance_2d, normalize_angle
from utils.constants import MAX_SPEED, CROUCH_SPEED, WALK_SPEED


class MoveState(Enum):
    IDLE = auto()
    WALKING = auto()
    RUNNING = auto()
    CROUCHING = auto()
    JUMPING = auto()
    BHOP = auto()
    PEEKING = auto()


@dataclass
class MovementInput:
    """Represents the desired movement inputs for one tick."""
    forward: float = 0.0    # -1 (back) … +1 (forward)
    strafe: float = 0.0     # -1 (left)  … +1 (right)
    jump: bool = False
    crouch: bool = False
    walk: bool = False       # hold shift → silent movement
    attack: bool = False


@dataclass
class MovementController:
    """
    Generates realistic movement inputs based on a target position and
    current game state.
    """

    difficulty: dict = field(default_factory=dict)
    logger: Optional[logging.Logger] = None

    # --- internal state ---
    _state: MoveState = field(default=MoveState.IDLE, init=False)
    _strafe_timer: float = field(default=0.0, init=False)
    _strafe_dir: float = field(default=1.0, init=False)
    _bhop_timer: float = field(default=0.0, init=False)
    _peek_origin: Optional[Tuple] = field(default=None, init=False)
    _velocity: List[float] = field(default_factory=lambda: [0.0, 0.0, 0.0], init=False)
    _rng: random.Random = field(default_factory=random.Random, init=False)

    def __post_init__(self):
        self._log = self.logger or logging.getLogger(__name__)
        quality = self.difficulty.get("movement_quality", 0.7)
        # Strafe interval scales with movement quality (100–200 ms)
        self._strafe_interval = lerp(0.200, 0.100, quality)

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def navigate_to(
        self,
        current_pos: Tuple[float, float, float],
        target_pos: Tuple[float, float, float],
        current_yaw: float,
        enemies_nearby: bool = False,
        is_peeking: bool = False,
    ) -> MovementInput:
        """
        Compute movement input to move from *current_pos* toward
        *target_pos* while applying realistic human-like behaviour.
        """
        dist = distance_2d(current_pos, target_pos)

        if dist < 8.0:
            self._state = MoveState.IDLE
            return MovementInput()

        # Derive the bearing to the target
        dx = target_pos[0] - current_pos[0]
        dy = target_pos[1] - current_pos[1]
        target_yaw = math.degrees(math.atan2(dy, dx))
        delta_yaw = normalize_angle(target_yaw - current_yaw)

        # Decompose into forward/strafe components
        rad = math.radians(delta_yaw)
        fwd = math.cos(rad)
        strafe = math.sin(rad)

        inp = MovementInput(forward=clamp(fwd, -1.0, 1.0), strafe=clamp(strafe, -1.0, 1.0))

        if enemies_nearby:
            inp = self._apply_combat_movement(inp, current_pos, current_yaw)
        elif is_peeking:
            inp = self._apply_peek_movement(inp)
        else:
            self._state = MoveState.RUNNING

        # Occasionally walk to reduce sound signature
        if self._state != MoveState.BHOP and self._rng.random() < 0.08:
            inp.walk = True

        return inp

    def strafe_in_place(self, current_yaw: float) -> MovementInput:
        """Counter-strafe / jiggle-peek pattern (AD alternation)."""
        now = time.monotonic()
        if now - self._strafe_timer >= self._strafe_interval:
            self._strafe_dir *= -1
            self._strafe_timer = now

        return MovementInput(strafe=self._strafe_dir)

    def bunny_hop(
        self,
        current_pos: Tuple[float, float, float],
        target_pos: Tuple[float, float, float],
        current_yaw: float,
        on_ground: bool,
    ) -> MovementInput:
        """
        Bunny-hop movement – jump at the apex of each hop with a
        configurable success rate.
        """
        base = self.navigate_to(current_pos, target_pos, current_yaw)
        quality = self.difficulty.get("movement_quality", 0.7)

        if on_ground and self._rng.random() < quality:
            base.jump = True
            self._state = MoveState.BHOP
        return base

    def crouch_move(
        self,
        current_pos: Tuple[float, float, float],
        target_pos: Tuple[float, float, float],
        current_yaw: float,
    ) -> MovementInput:
        """Move while crouching (tactical, silent)."""
        inp = self.navigate_to(current_pos, target_pos, current_yaw)
        inp.crouch = True
        self._state = MoveState.CROUCHING
        return inp

    def jump_peek(
        self,
        origin: Tuple[float, float, float],
        peek_direction: float,
    ) -> List[MovementInput]:
        """
        Generate a short sequence of inputs for a jump-peek over a corner.
        Returns a list of (input, duration_ms) pairs.
        """
        sequence: List[MovementInput] = []
        # Step 1: move toward corner
        sequence.append(MovementInput(strafe=1.0 if peek_direction > 0 else -1.0))
        # Step 2: jump
        inp = MovementInput(strafe=1.0 if peek_direction > 0 else -1.0, jump=True)
        sequence.append(inp)
        # Step 3: return
        sequence.append(MovementInput(strafe=-1.0 if peek_direction > 0 else 1.0))
        return sequence

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _apply_combat_movement(
        self, base: MovementInput, pos, yaw: float
    ) -> MovementInput:
        """Add counter-strafing jitter during an engagement."""
        now = time.monotonic()
        if now - self._strafe_timer >= self._strafe_interval:
            self._strafe_dir *= -1
            self._strafe_timer = now

        noise = self._rng.uniform(-0.15, 0.15)
        base.strafe = clamp(self._strafe_dir + noise, -1.0, 1.0)
        self._state = MoveState.PEEKING
        return base

    def _apply_peek_movement(self, base: MovementInput) -> MovementInput:
        """Slightly reduce speed and add micro-adjustments during a peek."""
        base.forward = clamp(base.forward * 0.6, -1.0, 1.0)
        self._state = MoveState.PEEKING
        return base
