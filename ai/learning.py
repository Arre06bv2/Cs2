"""
Experience and learning system.

Records round outcomes and individual engagements, then adjusts bot
parameters (aim accuracy, aggression, etc.) over time using a simple
exponential moving average.
"""
from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class RoundOutcome:
    """Stats recorded at the end of each round."""
    round_number: int = 0
    won: bool = False
    kills: int = 0
    deaths: int = 0
    damage_dealt: int = 0
    utility_used: int = 0
    economy_spent: int = 0
    objective_completed: bool = False


@dataclass
class MatchStats:
    """Aggregated match statistics."""
    rounds_played: int = 0
    rounds_won: int = 0
    total_kills: int = 0
    total_deaths: int = 0
    total_damage: int = 0

    @property
    def kd_ratio(self) -> float:
        return self.total_kills / max(self.total_deaths, 1)

    @property
    def win_rate(self) -> float:
        return self.rounds_won / max(self.rounds_played, 1)


class ExperienceSystem:
    """
    Lightweight reinforcement-style learning system.

    Adjusts the effective difficulty/behaviour parameters based on
    observed performance using exponential moving averages.

    Parameters
    ----------
    difficulty:
        Mutable difficulty dict whose values will be tuned.
    learning_rate:
        How quickly parameters adapt (0 = never, 1 = instant).
    experience_decay:
        Weight given to past experience (0 = forget, 1 = remember all).
    save_path:
        If set, stats are persisted to this JSON file.
    logger:
        Optional logger.
    """

    def __init__(
        self,
        difficulty: dict,
        learning_rate: float = 0.05,
        experience_decay: float = 0.99,
        save_path: Optional[str] = None,
        logger: Optional[logging.Logger] = None,
    ) -> None:
        self._diff = difficulty
        self._lr = learning_rate
        self._decay = experience_decay
        self._save_path = save_path
        self._log = logger or logging.getLogger(__name__)

        self._history: List[RoundOutcome] = []
        self._match_stats = MatchStats()
        self._ema_win_rate: float = 0.5    # Exponential moving average of win rate

        if save_path and os.path.exists(save_path):
            self._load()

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def record_round(self, outcome: RoundOutcome) -> None:
        """Record the outcome of a completed round and update parameters."""
        self._history.append(outcome)
        self._update_match_stats(outcome)
        self._adapt_parameters(outcome)
        if self._save_path:
            self._save()

    @property
    def match_stats(self) -> MatchStats:
        return self._match_stats

    def get_difficulty(self) -> dict:
        """Return the (possibly tuned) difficulty parameters."""
        return dict(self._diff)

    # ------------------------------------------------------------------
    # Adaptation
    # ------------------------------------------------------------------

    def _update_match_stats(self, outcome: RoundOutcome) -> None:
        s = self._match_stats
        s.rounds_played += 1
        s.rounds_won += int(outcome.won)
        s.total_kills += outcome.kills
        s.total_deaths += outcome.deaths
        s.total_damage += outcome.damage_dealt

    def _adapt_parameters(self, outcome: RoundOutcome) -> None:
        """
        Slightly adjust difficulty parameters based on round result.
        Winning → nudge toward harder; losing → nudge toward easier.
        """
        alpha = self._lr
        win = 1.0 if outcome.won else 0.0
        self._ema_win_rate = self._decay * self._ema_win_rate + (1 - self._decay) * win

        target_win_rate = 0.5
        delta = self._ema_win_rate - target_win_rate  # positive → winning too much

        # Adjust accuracy: if winning too easily, reduce jitter (make harder);
        # if losing a lot, increase jitter slightly (make easier).
        current_jitter = self._diff.get("aim_jitter", 1.2)
        new_jitter = current_jitter + alpha * delta * 0.5
        self._diff["aim_jitter"] = max(0.1, min(4.0, new_jitter))

        # Adjust reaction time
        current_rt = self._diff.get("reaction_time_ms", 250)
        new_rt = current_rt - alpha * delta * 20
        self._diff["reaction_time_ms"] = max(50, min(600, new_rt))

        self._log.debug(
            "Learning: win_ema=%.2f jitter=%.2f reaction_ms=%.0f",
            self._ema_win_rate,
            self._diff["aim_jitter"],
            self._diff["reaction_time_ms"],
        )

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def _save(self) -> None:
        data: Dict[str, Any] = {
            "match_stats": asdict(self._match_stats),
            "difficulty": self._diff,
            "ema_win_rate": self._ema_win_rate,
        }
        os.makedirs(os.path.dirname(self._save_path) or ".", exist_ok=True)
        with open(self._save_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def _load(self) -> None:
        try:
            with open(self._save_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            ms = data.get("match_stats", {})
            self._match_stats = MatchStats(**ms)
            self._diff.update(data.get("difficulty", {}))
            self._ema_win_rate = data.get("ema_win_rate", 0.5)
            self._log.info("Loaded experience from %s", self._save_path)
        except Exception as exc:  # pylint: disable=broad-except
            self._log.warning("Could not load experience: %s", exc)
