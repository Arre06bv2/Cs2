"""
Utility / grenade management system.

Decides when and where to throw grenades (smokes, flashes, HEs,
molotovs), and manages the grenade inventory.
"""
from __future__ import annotations

import logging
import random
import time
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Dict, List, Optional, Tuple

from utils.helpers import distance_3d, clamp


class GrenadeType(Enum):
    SMOKE = "smoke"
    FLASH = "flash"
    HE = "he"
    MOLOTOV = "molotov"
    INCGRENADE = "incgrenade"
    DECOY = "decoy"


@dataclass
class ThrowDecision:
    """Instructions for throwing a single grenade."""
    grenade: GrenadeType
    target_position: Tuple[float, float, float]
    delay_ms: float = 0.0          # Wait this long before throwing
    jump_throw: bool = False        # Execute a jump-throw


SMOKE_SPOTS: Dict[str, List[Tuple[str, Tuple]]] = {
    "de_dust2": [
        ("mid_smoke",     (400.0,  600.0, -128.0)),
        ("b_door_smoke",  (-650.0, 1100.0, -128.0)),
        ("a_site_smoke",  (1200.0, 2700.0, -128.0)),
    ],
    "de_mirage": [
        ("jungle_smoke",  (-200.0, 1500.0, -128.0)),
        ("ct_smoke",      ( 200.0, 1600.0, -128.0)),
        ("b_site_smoke",  (-1700.0, 1200.0, -128.0)),
    ],
    "de_inferno": [
        ("banana_smoke",  (-700.0, 0.0, -128.0)),
        ("ct_smoke",      ( 700.0, 1300.0, -128.0)),
        ("b_car_smoke",   (-900.0, 550.0, -128.0)),
    ],
}

FLASH_SPOTS: Dict[str, List[Tuple[str, Tuple]]] = {
    "de_dust2": [
        ("long_flash",    (1000.0, 2400.0, -128.0)),
        ("b_flash",       ( -500.0,  900.0, -128.0)),
    ],
    "de_mirage": [
        ("a_main_flash",  (  100.0, 2400.0, -128.0)),
        ("window_flash",  (   50.0, 1100.0, -128.0)),
    ],
    "de_inferno": [
        ("banana_flash",  ( -800.0,  200.0, -128.0)),
        ("a_site_flash",  ( 1600.0, 1500.0, -128.0)),
    ],
}


class UtilityManager:
    """
    Manages grenade inventory and decides when/where to throw utilities.
    """

    # How close to a known smoke spot before we consider throwing
    SMOKE_TRIGGER_RADIUS: float = 400.0
    # Minimum time between grenade throws (seconds)
    THROW_COOLDOWN: float = 2.0

    def __init__(
        self,
        difficulty: dict,
        logger: Optional[logging.Logger] = None,
    ) -> None:
        self._diff = difficulty
        self._log = logger or logging.getLogger(__name__)
        self._rng = random.Random()

        self._grenade_usage: float = difficulty.get("grenade_usage", 0.5)
        self._inventory: Dict[GrenadeType, int] = {}
        self._last_throw_time: float = 0.0

    # ------------------------------------------------------------------
    # Inventory management
    # ------------------------------------------------------------------

    def update_inventory(self, grenades: List[str]) -> None:
        """
        Refresh the grenade inventory from a list of grenade names
        (as returned by the GSI client).
        """
        self._inventory.clear()
        mapping = {
            "smoke":      GrenadeType.SMOKE,
            "flash":      GrenadeType.FLASH,
            "flashbang":  GrenadeType.FLASH,
            "he":         GrenadeType.HE,
            "hegrenade":  GrenadeType.HE,
            "molotov":    GrenadeType.MOLOTOV,
            "incgrenade": GrenadeType.INCGRENADE,
            "decoy":      GrenadeType.DECOY,
        }
        for g in grenades:
            key = g.lower().strip()
            gtype = mapping.get(key)
            if gtype:
                self._inventory[gtype] = self._inventory.get(gtype, 0) + 1

    def has_grenade(self, gtype: GrenadeType) -> bool:
        return self._inventory.get(gtype, 0) > 0

    def use_grenade(self, gtype: GrenadeType) -> None:
        if self._inventory.get(gtype, 0) > 0:
            self._inventory[gtype] -= 1

    # ------------------------------------------------------------------
    # Throw decision
    # ------------------------------------------------------------------

    def consider_throw(
        self,
        bot_position: Tuple[float, float, float],
        map_name: str,
        phase: str,
        enemies_nearby: bool,
        pushing: bool,
    ) -> Optional[ThrowDecision]:
        """
        Evaluate the current situation and return a *ThrowDecision* if a
        grenade should be thrown now, or *None* otherwise.
        """
        now = time.monotonic()
        if now - self._last_throw_time < self.THROW_COOLDOWN:
            return None

        # Random roll to limit grenade throw frequency
        if self._rng.random() > self._grenade_usage:
            return None

        # During a push: try to smoke/flash choke points
        if pushing:
            decision = self._try_smoke(bot_position, map_name)
            if decision:
                self._last_throw_time = now
                return decision
            decision = self._try_flash(bot_position, map_name)
            if decision:
                self._last_throw_time = now
                return decision

        # Enemies nearby: throw HE or molotov
        if enemies_nearby:
            decision = self._try_damage_nade(bot_position)
            if decision:
                self._last_throw_time = now
                return decision

        return None

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _try_smoke(
        self, bot_pos: Tuple, map_name: str
    ) -> Optional[ThrowDecision]:
        if not self.has_grenade(GrenadeType.SMOKE):
            return None
        spots = SMOKE_SPOTS.get(map_name, [])
        for _, pos in spots:
            if distance_3d(bot_pos, pos) < self.SMOKE_TRIGGER_RADIUS:
                return ThrowDecision(
                    grenade=GrenadeType.SMOKE,
                    target_position=pos,
                    delay_ms=self._rng.uniform(100, 300),
                )
        return None

    def _try_flash(
        self, bot_pos: Tuple, map_name: str
    ) -> Optional[ThrowDecision]:
        if not self.has_grenade(GrenadeType.FLASH):
            return None
        spots = FLASH_SPOTS.get(map_name, [])
        for _, pos in spots:
            if distance_3d(bot_pos, pos) < self.SMOKE_TRIGGER_RADIUS:
                return ThrowDecision(
                    grenade=GrenadeType.FLASH,
                    target_position=pos,
                    delay_ms=self._rng.uniform(50, 200),
                    jump_throw=self._rng.random() < 0.3,
                )
        return None

    def _try_damage_nade(
        self, bot_pos: Tuple
    ) -> Optional[ThrowDecision]:
        for gtype in (GrenadeType.MOLOTOV, GrenadeType.INCGRENADE, GrenadeType.HE):
            if self.has_grenade(gtype):
                # Throw slightly ahead of current position
                offset = (
                    bot_pos[0] + self._rng.uniform(-50, 200),
                    bot_pos[1] + self._rng.uniform(-50, 200),
                    bot_pos[2],
                )
                return ThrowDecision(
                    grenade=gtype,
                    target_position=offset,
                    delay_ms=self._rng.uniform(0, 150),
                )
        return None
