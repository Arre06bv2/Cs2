"""
Behavior patterns and personalities.

Maps the abstract personality label (aggressive, passive, balanced,
lurker, support) to concrete parameter modifiers that influence how
other bot systems behave.
"""
from __future__ import annotations

import logging
import random
from dataclasses import dataclass
from typing import Optional


@dataclass
class BehaviorProfile:
    """
    Scaling factors applied on top of the base difficulty parameters.
    All values are multipliers (1.0 = no change).
    """
    # Movement
    aggression: float = 1.0        # How aggressively the bot peeks/pushes
    rotation_speed: float = 1.0    # How quickly it rotates to threats
    retreat_threshold: float = 0.3  # HP fraction below which it retreats

    # Combat
    engagement_range: float = 1.0  # Multiplier on max engagement distance
    burst_aggression: float = 1.0  # Tendency to fire longer bursts

    # Utility
    utility_frequency: float = 1.0 # How often to throw grenades

    # Economy
    saving_tendency: float = 1.0   # Tendency to save money

    # Team
    support_tendency: float = 0.0  # How often to prioritize team support


# Predefined personality profiles
PERSONALITIES: dict = {
    "aggressive": BehaviorProfile(
        aggression=1.4,
        rotation_speed=1.2,
        retreat_threshold=0.15,
        engagement_range=1.3,
        burst_aggression=1.3,
        utility_frequency=0.8,
        saving_tendency=0.6,
        support_tendency=0.1,
    ),
    "passive": BehaviorProfile(
        aggression=0.5,
        rotation_speed=0.8,
        retreat_threshold=0.45,
        engagement_range=0.7,
        burst_aggression=0.7,
        utility_frequency=1.0,
        saving_tendency=1.4,
        support_tendency=0.3,
    ),
    "balanced": BehaviorProfile(
        aggression=1.0,
        rotation_speed=1.0,
        retreat_threshold=0.30,
        engagement_range=1.0,
        burst_aggression=1.0,
        utility_frequency=1.0,
        saving_tendency=1.0,
        support_tendency=0.2,
    ),
    "lurker": BehaviorProfile(
        aggression=0.7,
        rotation_speed=0.9,
        retreat_threshold=0.25,
        engagement_range=0.9,
        burst_aggression=0.8,
        utility_frequency=1.2,
        saving_tendency=0.9,
        support_tendency=0.05,
    ),
    "support": BehaviorProfile(
        aggression=0.8,
        rotation_speed=1.1,
        retreat_threshold=0.35,
        engagement_range=0.8,
        burst_aggression=0.7,
        utility_frequency=1.5,
        saving_tendency=1.1,
        support_tendency=0.7,
    ),
}


class BehaviorEngine:
    """
    Applies personality-based modifiers to bot decision parameters
    and provides a few high-level behavioral helpers.
    """

    def __init__(
        self,
        personality: str = "balanced",
        logger: Optional[logging.Logger] = None,
    ) -> None:
        self._log = logger or logging.getLogger(__name__)
        self._rng = random.Random()
        self.set_personality(personality)

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def set_personality(self, personality: str) -> None:
        """Switch to a named personality profile."""
        if personality not in PERSONALITIES:
            self._log.warning(
                "Unknown personality '%s', falling back to 'balanced'", personality
            )
            personality = "balanced"
        self._personality = personality
        self._profile = PERSONALITIES[personality]
        self._log.info("Behavior personality set to '%s'", personality)

    @property
    def profile(self) -> BehaviorProfile:
        return self._profile

    def should_peek(self, risk: float) -> bool:
        """Return True if the bot should peek given the current risk level."""
        threshold = 0.6 / self._profile.aggression
        noise = self._rng.uniform(-0.05, 0.05)
        return (risk + noise) < threshold

    def should_retreat(self, hp: int, max_hp: int = 100) -> bool:
        """Return True if the bot should fall back due to low health."""
        return (hp / max_hp) < self._profile.retreat_threshold

    def should_save(self, money: int, save_threshold: int) -> bool:
        """Return True if the bot should save economy this round."""
        adjusted = save_threshold * self._profile.saving_tendency
        return money < adjusted

    def engagement_range(self, base_range: float) -> float:
        """Return the effective engagement range for this personality."""
        return base_range * self._profile.engagement_range

    def utility_roll(self) -> bool:
        """Random roll weighted by utility_frequency (True → throw grenade)."""
        return self._rng.random() < (0.5 * self._profile.utility_frequency)

    def support_roll(self) -> bool:
        """Random roll for whether to perform a support action."""
        return self._rng.random() < self._profile.support_tendency

    def apply_to_difficulty(self, difficulty: dict) -> dict:
        """
        Return a copy of *difficulty* with personality multipliers applied.
        """
        d = dict(difficulty)
        # Reaction time: aggressive bots react faster
        rt = d.get("reaction_time_ms", 250)
        d["reaction_time_ms"] = rt / self._profile.aggression

        # Grenade usage
        gu = d.get("grenade_usage", 0.5)
        d["grenade_usage"] = min(1.0, gu * self._profile.utility_frequency)

        # Economy saving
        ee = d.get("economy_efficiency", 0.7)
        d["economy_efficiency"] = min(1.0, ee / self._profile.saving_tendency)

        return d
