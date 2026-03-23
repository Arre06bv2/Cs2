"""
Economy management: buy decisions based on round money and team economy.
"""
from __future__ import annotations

import logging
import random
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Dict, List, Optional, Tuple

from utils.constants import (
    WEAPON_PRICES, TEAM_T, TEAM_CT,
)


class BuyStrategy(Enum):
    FULL_BUY = auto()      # Best loadout money can buy
    FORCE_BUY = auto()     # Spend everything even if suboptimal
    SAVE = auto()          # Save for next round
    ECO = auto()           # Minimal spend (pistol only)
    HALF_BUY = auto()      # Partial: armour + pistol upgrade


@dataclass
class LoadoutDecision:
    """Weapons and items to purchase this round."""
    primary: Optional[str] = None
    secondary: Optional[str] = None
    kevlar: bool = False
    helmet: bool = False
    defuse_kit: bool = False    # CT only
    grenades: List[str] = field(default_factory=list)
    total_cost: int = 0
    strategy: BuyStrategy = BuyStrategy.ECO


class EconomyManager:
    """
    Decides what to buy each round based on:
    - Available money
    - Team economy (allies' money)
    - Round number
    - Win/loss streak
    - Team role (T or CT)
    """

    # Thresholds (USD)
    SAVE_THRESHOLD: int = 2000
    FORCE_BUY_THRESHOLD: int = 3100
    FULL_BUY_THRESHOLD: int = 4700

    # Preferred primary weapons per side
    CT_RIFLES = ["m4a1_s", "m4a1", "aug"]
    T_RIFLES = ["ak47", "sg556", "galil"]
    SNIPER_RIFLES = ["awp", "scout"]
    SMG_LIST = ["mp9", "mac10", "ump45"]

    def __init__(
        self,
        difficulty: dict,
        team: str = TEAM_CT,
        logger: Optional[logging.Logger] = None,
    ) -> None:
        self._diff = difficulty
        self._team = team
        self._log = logger or logging.getLogger(__name__)
        self._rng = random.Random()
        self._economy_eff: float = difficulty.get("economy_efficiency", 0.7)

        # Apply thresholds from difficulty
        base = difficulty.get("economy_efficiency", 0.7)
        self.SAVE_THRESHOLD = int(2000 * (1.0 + (1.0 - base) * 0.5))
        self.FORCE_BUY_THRESHOLD = int(3100 * base)
        self.FULL_BUY_THRESHOLD = int(4700 * base)

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def decide_buy(
        self,
        money: int,
        team: Optional[str] = None,
        allies_money: Optional[List[int]] = None,
        round_number: int = 1,
        consecutive_losses: int = 0,
        has_rifle: bool = False,
    ) -> LoadoutDecision:
        """
        Return a *LoadoutDecision* for the given economic situation.
        """
        team = team or self._team
        strategy = self._choose_strategy(
            money, allies_money, consecutive_losses, has_rifle
        )
        return self._build_loadout(strategy, money, team)

    def update_team(self, team: str) -> None:
        """Update which side the bot is playing."""
        self._team = team

    # ------------------------------------------------------------------
    # Strategy selection
    # ------------------------------------------------------------------

    def _choose_strategy(
        self,
        money: int,
        allies_money: Optional[List[int]],
        consecutive_losses: int,
        has_rifle: bool,
    ) -> BuyStrategy:
        # If teammates are saving, drop economy to match
        team_avg = (
            sum(allies_money) / len(allies_money) if allies_money else money
        )

        if money >= self.FULL_BUY_THRESHOLD:
            return BuyStrategy.FULL_BUY

        if money >= self.FORCE_BUY_THRESHOLD and consecutive_losses >= 2:
            return BuyStrategy.FORCE_BUY

        if money < self.SAVE_THRESHOLD:
            return BuyStrategy.SAVE

        if team_avg < self.FORCE_BUY_THRESHOLD and self._rng.random() < 0.6:
            # Match teammates on an eco/force-buy
            if money < self.FORCE_BUY_THRESHOLD:
                return BuyStrategy.ECO

        return BuyStrategy.HALF_BUY

    # ------------------------------------------------------------------
    # Loadout building
    # ------------------------------------------------------------------

    def _build_loadout(
        self, strategy: BuyStrategy, budget: int, team: str
    ) -> LoadoutDecision:
        decision = LoadoutDecision(strategy=strategy)
        remaining = budget

        if strategy == BuyStrategy.SAVE:
            return decision   # Buy nothing

        if strategy == BuyStrategy.ECO:
            # Only buy secondary upgrade if affordable
            pistol, cost = self._best_affordable(["p250", "deagle"], remaining)
            decision.secondary = pistol
            remaining -= cost
            decision.total_cost = budget - remaining
            return decision

        # Armour first (always priority)
        if remaining >= WEAPON_PRICES["kevlar"]:
            decision.kevlar = True
            remaining -= WEAPON_PRICES["kevlar"]
            if remaining >= WEAPON_PRICES["helmet"]:
                decision.helmet = True
                remaining -= WEAPON_PRICES["helmet"]

        # Defuse kit for CT
        if team == TEAM_CT and not decision.defuse_kit:
            kit_cost = WEAPON_PRICES["defuse_kit"]
            if remaining >= kit_cost:
                decision.defuse_kit = True
                remaining -= kit_cost

        if strategy in (BuyStrategy.FULL_BUY, BuyStrategy.FORCE_BUY):
            # Primary weapon
            candidates = self.CT_RIFLES if team == TEAM_CT else self.T_RIFLES
            # Occasionally pick a sniper
            if self._rng.random() < 0.15 and remaining >= WEAPON_PRICES["awp"]:
                candidates = self.SNIPER_RIFLES

            primary, cost = self._best_affordable(candidates, remaining)
            if primary:
                decision.primary = primary
                remaining -= cost

        elif strategy == BuyStrategy.HALF_BUY:
            # SMG or cheap rifle
            smg, cost = self._best_affordable(self.SMG_LIST, remaining)
            if smg:
                decision.primary = smg
                remaining -= cost

        # Grenades
        grenade_budget = min(remaining, int(WEAPON_PRICES["smoke"] * self._diff.get("grenade_usage", 0.5) * 2))
        grenades, g_cost = self._buy_grenades(grenade_budget, team)
        decision.grenades = grenades
        remaining -= g_cost

        decision.total_cost = budget - remaining
        return decision

    def _best_affordable(
        self, candidates: List[str], budget: int
    ) -> Tuple[Optional[str], int]:
        """Return the first candidate we can afford, else (None, 0)."""
        for item in candidates:
            price = WEAPON_PRICES.get(item, 0)
            if budget >= price:
                return item, price
        return None, 0

    def _buy_grenades(
        self, budget: int, team: str
    ) -> Tuple[List[str], int]:
        """Choose grenades to purchase within *budget*."""
        priority = ["smoke", "flash", "he"]
        if team == TEAM_T:
            priority = ["molotov", "smoke", "flash", "he"]

        purchased: List[str] = []
        spent = 0
        for g in priority:
            cost = WEAPON_PRICES.get(g, 0)
            if spent + cost <= budget:
                purchased.append(g)
                spent += cost
        return purchased, spent
