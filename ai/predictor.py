"""
Enemy position predictor.

Uses a simple Kalman-filter-inspired approach to predict where enemies
will be when the bot's aim is ready, accounting for their last known
velocity and direction.
"""
from __future__ import annotations

import logging
import math
import time
from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple

from utils.helpers import clamp


Vector3 = Tuple[float, float, float]


@dataclass
class EnemyTrack:
    """Tracks one enemy player's state over time."""
    player_id: str
    position: Vector3 = (0.0, 0.0, 0.0)
    velocity: Vector3 = (0.0, 0.0, 0.0)
    last_seen: float = field(default_factory=time.monotonic)
    visible: bool = False
    health: int = 100

    # Kalman-style uncertainty
    position_variance: float = 100.0


class EnemyPredictor:
    """
    Maintains a per-enemy track table and predicts enemy positions.

    Parameters
    ----------
    max_stale_seconds:
        Forget a track if we haven't seen the enemy for this long.
    logger:
        Optional logger.
    """

    MAX_PREDICTION_SECONDS: float = 2.0
    UNCERTAINTY_GROWTH: float = 150.0  # units² per second of absence

    def __init__(
        self,
        max_stale_seconds: float = 5.0,
        logger: Optional[logging.Logger] = None,
    ) -> None:
        self._max_stale = max_stale_seconds
        self._log = logger or logging.getLogger(__name__)
        self._tracks: Dict[str, EnemyTrack] = {}

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def update(
        self,
        player_id: str,
        position: Vector3,
        health: int = 100,
        visible: bool = True,
    ) -> None:
        """
        Update the track for *player_id* with a new observation.
        """
        now = time.monotonic()
        if player_id in self._tracks:
            old = self._tracks[player_id]
            dt = now - old.last_seen
            if dt > 0:
                vx = (position[0] - old.position[0]) / dt
                vy = (position[1] - old.position[1]) / dt
                vz = (position[2] - old.position[2]) / dt
                # Low-pass filter on velocity
                alpha = 0.35
                velocity = (
                    alpha * vx + (1 - alpha) * old.velocity[0],
                    alpha * vy + (1 - alpha) * old.velocity[1],
                    alpha * vz + (1 - alpha) * old.velocity[2],
                )
            else:
                velocity = old.velocity
        else:
            velocity = (0.0, 0.0, 0.0)

        self._tracks[player_id] = EnemyTrack(
            player_id=player_id,
            position=position,
            velocity=velocity,
            last_seen=now,
            visible=visible,
            health=health,
            position_variance=10.0,  # fresh observation → low uncertainty
        )

    def predict(
        self,
        player_id: str,
        lookahead_seconds: float = 0.1,
    ) -> Optional[Tuple[Vector3, float]]:
        """
        Predict where *player_id* will be in *lookahead_seconds*.

        Returns ``(predicted_position, uncertainty_radius)`` or ``None``
        if the track is too stale.
        """
        track = self._tracks.get(player_id)
        if track is None:
            return None

        now = time.monotonic()
        staleness = now - track.last_seen

        if staleness > self._max_stale:
            del self._tracks[player_id]
            return None

        t = clamp(lookahead_seconds, 0.0, self.MAX_PREDICTION_SECONDS)
        px = track.position[0] + track.velocity[0] * t
        py = track.position[1] + track.velocity[1] * t
        pz = track.position[2] + track.velocity[2] * t

        # Uncertainty grows with time since last seen
        uncertainty = math.sqrt(
            track.position_variance
            + staleness * self.UNCERTAINTY_GROWTH
        )
        return (px, py, pz), uncertainty

    def remove_player(self, player_id: str) -> None:
        self._tracks.pop(player_id, None)

    def get_all_tracks(self) -> Dict[str, EnemyTrack]:
        """Return all active (non-stale) tracks."""
        now = time.monotonic()
        stale = [pid for pid, t in self._tracks.items()
                 if now - t.last_seen > self._max_stale]
        for pid in stale:
            del self._tracks[pid]
        return dict(self._tracks)

    def visible_enemies(self) -> Dict[str, EnemyTrack]:
        """Return only tracks that are currently marked visible."""
        return {pid: t for pid, t in self.get_all_tracks().items() if t.visible}
