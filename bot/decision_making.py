"""
AI decision-making system: decision trees, risk assessment,
objective prioritisation, and rotation logic.
"""
from __future__ import annotations

import logging
import random
import time
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any, Dict, List, Optional, Tuple

from utils.helpers import clamp, distance_3d
from utils.constants import (
    TEAM_T, TEAM_CT,
    PHASE_FREEZETIME, PHASE_LIVE, PHASE_OVER, PHASE_WARMUP,
    BOMB_TIMER_SECONDS, ROUND_TIME_SECONDS,
    DEFUSE_TIME_SECONDS, DEFUSE_TIME_KIT_SECONDS,
)


class BotObjective(Enum):
    IDLE = auto()
    BUY = auto()
    ROTATE = auto()
    RUSH_SITE = auto()
    PLANT_BOMB = auto()
    DEFUSE_BOMB = auto()
    HOLD_SITE = auto()
    LURK = auto()
    SUPPORT = auto()
    RETREAT = auto()
    ELIMINATE = auto()


@dataclass
class WorldState:
    """A snapshot of all information the bot cares about."""
    team: str = ""
    round_phase: str = ""
    round_time_remaining: float = ROUND_TIME_SECONDS
    bomb_planted: bool = False
    bomb_time_remaining: float = BOMB_TIMER_SECONDS
    bomb_position: Optional[Tuple[float, float, float]] = None
    has_kit: bool = False

    bot_position: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    bot_health: int = 100
    bot_armor: int = 0
    bot_money: int = 0
    bot_alive: bool = True
    active_weapon: str = ""

    allies_alive: int = 5
    enemies_alive: int = 5
    enemies_spotted: List[Dict[str, Any]] = field(default_factory=list)

    current_objective: BotObjective = BotObjective.IDLE
    target_position: Optional[Tuple[float, float, float]] = None


class DecisionEngine:
    """
    High-level tactical decision engine.

    Evaluates the *WorldState* every tick and returns an updated
    *BotObjective* together with a target position.
    """

    def __init__(
        self,
        difficulty: dict,
        map_data: dict,
        personality: str = "balanced",
        logger: Optional[logging.Logger] = None,
    ) -> None:
        self._diff = difficulty
        self._map_data = map_data
        self._personality = personality
        self._log = logger or logging.getLogger(__name__)
        self._rng = random.Random()

        self._decision_delay: float = difficulty.get("decision_delay_ms", 300) / 1000.0
        self._last_decision: float = 0.0
        self._current_objective: BotObjective = BotObjective.IDLE
        self._target_pos: Optional[Tuple[float, float, float]] = None

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def update(self, world: WorldState) -> Tuple[BotObjective, Optional[Tuple]]:
        """
        Evaluate current conditions and return (objective, target_position).

        Rate-limited by *decision_delay* to simulate human think time.
        """
        now = time.monotonic()
        if now - self._last_decision < self._decision_delay:
            return self._current_objective, self._target_pos

        self._last_decision = now
        self._current_objective, self._target_pos = self._decide(world)
        return self._current_objective, self._target_pos

    # ------------------------------------------------------------------
    # Decision tree
    # ------------------------------------------------------------------

    def _decide(
        self, w: WorldState
    ) -> Tuple[BotObjective, Optional[Tuple]]:

        if w.round_phase in (PHASE_FREEZETIME, PHASE_WARMUP):
            return BotObjective.BUY, None

        if w.round_phase == PHASE_OVER:
            return BotObjective.IDLE, None

        if not w.bot_alive:
            return BotObjective.IDLE, None

        # ── Critical situations ─────────────────────────────────────────
        if w.bot_health < 30:
            return self._decide_retreat(w)

        # ── CT-side ────────────────────────────────────────────────────
        if w.team == TEAM_CT:
            return self._ct_decision(w)

        # ── T-side ─────────────────────────────────────────────────────
        return self._t_decision(w)

    # --- CT decision subtree ---

    def _ct_decision(
        self, w: WorldState
    ) -> Tuple[BotObjective, Optional[Tuple]]:
        if w.bomb_planted:
            # Defuse if close enough and time allows
            if w.bomb_position:
                dist = distance_3d(w.bot_position, w.bomb_position)
                defuse_time = (
                    DEFUSE_TIME_KIT_SECONDS if w.has_kit else DEFUSE_TIME_SECONDS
                )
                if dist < 200 and w.bomb_time_remaining > defuse_time + 1.0:
                    return BotObjective.DEFUSE_BOMB, w.bomb_position
                # Rotate toward bomb
                return BotObjective.ROTATE, w.bomb_position

        if w.enemies_spotted:
            return BotObjective.ELIMINATE, self._closest_enemy_pos(w)

        # Hold a site based on team composition
        return BotObjective.HOLD_SITE, self._pick_hold_position(w)

    # --- T decision subtree ---

    def _t_decision(
        self, w: WorldState
    ) -> Tuple[BotObjective, Optional[Tuple]]:
        if w.bomb_planted:
            # Guard the bomb
            return BotObjective.HOLD_SITE, w.bomb_position

        if w.enemies_spotted:
            risk = self._assess_risk(w)
            if risk < 0.45:
                return BotObjective.ELIMINATE, self._closest_enemy_pos(w)

        # Personality-driven site choice
        site_pos = self._pick_attack_site(w)
        if site_pos:
            return BotObjective.RUSH_SITE, site_pos

        return BotObjective.LURK, self._pick_lurk_position(w)

    # --- Low-health retreat ---

    def _decide_retreat(
        self, w: WorldState
    ) -> Tuple[BotObjective, Optional[Tuple]]:
        spawn = self._get_spawn(w.team)
        return BotObjective.RETREAT, spawn

    # ------------------------------------------------------------------
    # Risk assessment
    # ------------------------------------------------------------------

    def _assess_risk(self, w: WorldState) -> float:
        """
        Return a 0-1 risk score (0 = safe, 1 = very dangerous).
        Higher score → bot should avoid direct engagement.
        """
        health_factor = 1.0 - w.bot_health / 100.0
        num_factor = clamp(w.enemies_alive / max(w.allies_alive, 1), 0.0, 2.0) / 2.0
        time_factor = max(0.0, 1.0 - w.round_time_remaining / ROUND_TIME_SECONDS)
        return clamp((health_factor * 0.4 + num_factor * 0.4 + time_factor * 0.2), 0.0, 1.0)

    # ------------------------------------------------------------------
    # Position helpers
    # ------------------------------------------------------------------

    def _closest_enemy_pos(
        self, w: WorldState
    ) -> Optional[Tuple[float, float, float]]:
        if not w.enemies_spotted:
            return None
        closest = min(
            w.enemies_spotted,
            key=lambda e: distance_3d(w.bot_position, e.get("position", (0, 0, 0))),
        )
        return closest.get("position")

    def _pick_hold_position(
        self, w: WorldState
    ) -> Optional[Tuple[float, float, float]]:
        wps = self._get_waypoints(w)
        if not wps:
            return None
        positions = [
            "a_site", "b_site", "mid", "arch", "top_mid",
            "ct_spawn",
        ]
        for name in positions:
            if name in wps:
                pos = wps[name]
                return tuple(pos)
        return tuple(next(iter(wps.values())))

    def _pick_attack_site(
        self, w: WorldState
    ) -> Optional[Tuple[float, float, float]]:
        wps = self._get_waypoints(w)
        if not wps:
            return None
        sites = ["a_site", "b_site"]
        # Vary the site choice by personality
        if self._personality == "aggressive":
            site = self._rng.choice(sites)
        elif self._personality == "lurker":
            # Lurkers usually go to the less-defended site
            site = sites[-1]
        else:
            site = self._rng.choice(sites)

        pos = wps.get(site)
        return tuple(pos) if pos else None

    def _pick_lurk_position(
        self, w: WorldState
    ) -> Optional[Tuple[float, float, float]]:
        wps = self._get_waypoints(w)
        if not wps:
            return None
        lurk_spots = ["mid", "catwalk", "banana", "top_mid", "outside"]
        for spot in lurk_spots:
            if spot in wps:
                return tuple(wps[spot])
        return tuple(next(iter(wps.values())))

    def _get_spawn(
        self, team: str
    ) -> Optional[Tuple[float, float, float]]:
        # Return a generic safe position
        return (0.0, 0.0, 0.0)

    def _get_waypoints(self, w: WorldState) -> dict:
        maps = self._map_data.get("maps", {})
        # Try to look up the current map; fall back to the first map
        for map_name, mdata in maps.items():
            return mdata.get("waypoints", {})
        return {}

