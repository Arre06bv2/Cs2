"""
Main bot control loop.

Ties together all subsystems:
  - GSI client (game state)
  - Movement controller
  - Aim controller
  - Decision engine
  - Economy manager
  - Utility manager
  - AI: pathfinder, predictor, learner, behaviour engine
"""
from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional, Tuple

from bot.gsi_client import GSIClient
from bot.movement import MovementController, MovementInput
from bot.aiming import AimController, AimTarget
from bot.decision_making import DecisionEngine, BotObjective, WorldState
from bot.economy import EconomyManager
from bot.utility import UtilityManager

from ai.pathfinding import AStarPathfinder
from ai.predictor import EnemyPredictor
from ai.learning import ExperienceSystem, RoundOutcome
from ai.behavior import BehaviorEngine

from utils.constants import (
    PHASE_FREEZETIME, PHASE_LIVE, PHASE_OVER, PHASE_WARMUP,
    TEAM_T, TEAM_CT,
    HEAD_OFFSET_Z,
)
from utils.helpers import distance_3d


class BotController:
    """
    Orchestrates all subsystems and drives the main game loop.

    Parameters
    ----------
    bot_config:
        Full ``bot_config.json`` configuration dict.
    difficulty:
        Difficulty settings (one entry from ``difficulty.json``).
    map_data:
        Full ``map_data.json`` dict.
    logger:
        Logger instance.
    """

    TICK_RATE: float = 1.0 / 64.0   # 64-tick server target
    STATS_LOG_INTERVAL: float = 30.0

    def __init__(
        self,
        bot_config: dict,
        difficulty: dict,
        map_data: dict,
        logger: Optional[logging.Logger] = None,
    ) -> None:
        self._cfg = bot_config
        self._diff = dict(difficulty)
        self._map_data = map_data
        self._log = logger or logging.getLogger(__name__)

        # ── Sub-systems ──────────────────────────────────────────────
        gsi_cfg = bot_config.get("gsi", {})
        self._gsi = GSIClient(
            host=gsi_cfg.get("host", "127.0.0.1"),
            port=gsi_cfg.get("port", 3000),
            auth_token=gsi_cfg.get("auth_token", ""),
            on_update=self._on_gsi_update,
            logger=logger,
        )

        personality = bot_config.get("bot", {}).get("personality", "balanced")
        self._behavior = BehaviorEngine(personality=personality, logger=logger)

        # Apply personality to difficulty
        self._diff = self._behavior.apply_to_difficulty(self._diff)

        self._movement = MovementController(difficulty=self._diff, logger=logger)
        self._aim = AimController(difficulty=self._diff, logger=logger)

        self._decision = DecisionEngine(
            difficulty=self._diff,
            map_data=map_data,
            personality=personality,
            logger=logger,
        )
        self._economy = EconomyManager(
            difficulty=self._diff,
            team=TEAM_CT,
            logger=logger,
        )
        self._utility = UtilityManager(difficulty=self._diff, logger=logger)

        # AI
        waypoints = self._extract_waypoints()
        self._pathfinder = AStarPathfinder(waypoints=waypoints, logger=logger)
        self._predictor = EnemyPredictor(logger=logger)

        ai_cfg = bot_config.get("ai", {})
        self._learner = ExperienceSystem(
            difficulty=self._diff,
            learning_rate=ai_cfg.get("learning_rate", 0.05),
            experience_decay=ai_cfg.get("experience_decay", 0.99),
            save_path="data/experience.json" if ai_cfg.get("learning_enabled") else None,
            logger=logger,
        )

        # ── State ────────────────────────────────────────────────────
        self._running = False
        self._world = WorldState()
        self._current_path: List[Tuple] = []
        self._path_index: int = 0
        self._round_kills: int = 0
        self._round_damage: int = 0
        self._round_number: int = 0
        self._consecutive_losses: int = 0
        self._last_stats_log: float = 0.0
        self._last_phase: str = ""

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def run(self) -> None:
        """Start the GSI server and enter the main control loop."""
        self._gsi.start()
        self._running = True
        self._log.info("Bot control loop started (%.0f Hz)", 1 / self.TICK_RATE)

        next_tick = time.monotonic()
        while self._running:
            now = time.monotonic()
            if now < next_tick:
                time.sleep(next_tick - now)
            next_tick = time.monotonic() + self.TICK_RATE

            try:
                self._tick()
            except Exception as exc:  # pylint: disable=broad-except
                self._log.error("Tick error: %s", exc, exc_info=True)

    def shutdown(self) -> None:
        """Stop the control loop and clean up."""
        self._running = False
        self._gsi.stop()
        self._log.info(
            "Session summary – K:%d D:%d Win%%:%.0f%%",
            self._learner.match_stats.total_kills,
            self._learner.match_stats.total_deaths,
            self._learner.match_stats.win_rate * 100,
        )

    # ------------------------------------------------------------------
    # Main tick
    # ------------------------------------------------------------------

    def _tick(self) -> None:
        state = self._gsi.state
        if not state:
            return   # No GSI data yet

        self._update_world(state)
        self._handle_phase_transitions()

        phase = self._world.round_phase

        if phase == PHASE_FREEZETIME:
            self._handle_freeze_time()
            return

        if phase not in (PHASE_LIVE,):
            return

        if not self._world.bot_alive:
            return

        # ── Update predictor with visible enemies ─────────────────────
        self._update_enemy_tracks(state)

        # ── High-level decision ───────────────────────────────────────
        objective, target_pos = self._decision.update(self._world)
        self._world.current_objective = objective
        self._world.target_position = target_pos

        # ── Execute objective ─────────────────────────────────────────
        self._execute_objective(objective, target_pos)

        # ── Periodic stats logging ────────────────────────────────────
        now = time.monotonic()
        if now - self._last_stats_log > self.STATS_LOG_INTERVAL:
            self._log_stats()
            self._last_stats_log = now

    # ------------------------------------------------------------------
    # Phase handling
    # ------------------------------------------------------------------

    def _handle_freeze_time(self) -> None:
        """Buy weapons and plan the round."""
        money = self._gsi.player_money
        team = self._gsi.player_team or TEAM_CT
        loadout = self._economy.decide_buy(
            money=money,
            team=team,
            round_number=self._round_number,
            consecutive_losses=self._consecutive_losses,
        )
        self._log.info(
            "Buy phase [%s/%s] money=$%d → %s (cost=$%d)",
            loadout.strategy.name,
            team,
            money,
            loadout.primary or "pistol",
            loadout.total_cost,
        )

    def _handle_phase_transitions(self) -> None:
        phase = self._world.round_phase
        if phase != self._last_phase:
            if self._last_phase == PHASE_LIVE and phase == PHASE_OVER:
                self._end_round()
            elif phase == PHASE_FREEZETIME:
                self._start_round()
            self._last_phase = phase

    def _start_round(self) -> None:
        self._round_number += 1
        self._round_kills = 0
        self._round_damage = 0
        self._current_path = []
        self._path_index = 0
        self._log.debug("Round %d started", self._round_number)

    def _end_round(self) -> None:
        # Determine outcome from map round wins
        wins = self._gsi.get_map_round_wins()
        my_team = self._gsi.player_team
        last_win = list(wins.values())[-1] if wins else None
        won = (last_win == my_team) if last_win else False

        if won:
            self._consecutive_losses = 0
        else:
            self._consecutive_losses += 1

        outcome = RoundOutcome(
            round_number=self._round_number,
            won=won,
            kills=self._round_kills,
            deaths=0,   # not directly available via GSI in this example
            damage_dealt=self._round_damage,
        )
        self._learner.record_round(outcome)
        # Update difficulty with learned parameters
        self._diff.update(self._learner.get_difficulty())
        self._log.info(
            "Round %d ended – %s (K:%d)",
            self._round_number, "WIN" if won else "LOSS", self._round_kills
        )

    # ------------------------------------------------------------------
    # World state synchronisation
    # ------------------------------------------------------------------

    def _update_world(self, state: Dict[str, Any]) -> None:
        w = self._world
        w.team = self._gsi.player_team
        w.round_phase = self._gsi.round_phase
        w.bot_position = self._gsi.player_position
        w.bot_health = self._gsi.player_health
        w.bot_armor = self._gsi.player_armor
        w.bot_money = self._gsi.player_money
        w.bot_alive = w.bot_health > 0
        w.active_weapon = self._gsi.active_weapon

        bomb_state = self._gsi.bomb_state
        w.bomb_planted = bomb_state in ("planted", "exploded")

        # Alive counts
        all_players = self._gsi.get_all_players()
        my_team = w.team
        allies = 0
        enemies = 0
        enemy_list = []
        for pid, pdata in all_players.items():
            if not isinstance(pdata, dict):
                continue
            if pdata.get("team") == my_team:
                if pdata.get("state", {}).get("health", 0) > 0:
                    allies += 1
            else:
                hp = pdata.get("state", {}).get("health", 0)
                if hp > 0:
                    enemies += 1
                    pos_raw = pdata.get("position", "0,0,0")
                    try:
                        parts = [float(x) for x in str(pos_raw).split(",")]
                        pos = tuple(parts[:3])
                    except ValueError:
                        pos = (0.0, 0.0, 0.0)
                    enemy_list.append({"id": pid, "position": pos, "health": hp})

        w.allies_alive = allies
        w.enemies_alive = enemies
        w.enemies_spotted = enemy_list

    def _update_enemy_tracks(self, state: Dict[str, Any]) -> None:
        for enemy in self._world.enemies_spotted:
            pid = enemy.get("id", "unknown")
            pos = enemy.get("position", (0.0, 0.0, 0.0))
            hp = enemy.get("health", 100)
            self._predictor.update(pid, pos, health=hp, visible=True)

    # ------------------------------------------------------------------
    # Objective execution
    # ------------------------------------------------------------------

    def _execute_objective(
        self,
        objective: BotObjective,
        target_pos: Optional[Tuple],
    ) -> None:
        if objective == BotObjective.ELIMINATE:
            self._engage_nearest_enemy()
        elif objective in (BotObjective.RUSH_SITE, BotObjective.ROTATE,
                           BotObjective.HOLD_SITE, BotObjective.LURK,
                           BotObjective.SUPPORT, BotObjective.RETREAT):
            if target_pos:
                self._navigate_to(target_pos)
        elif objective == BotObjective.PLANT_BOMB:
            if target_pos:
                self._navigate_to(target_pos)
        elif objective == BotObjective.DEFUSE_BOMB:
            if target_pos:
                self._navigate_to(target_pos)
        # BUY and IDLE are handled elsewhere / no movement needed

        # Consider throwing a grenade
        pushing = objective in (BotObjective.RUSH_SITE, BotObjective.ROTATE)
        enemies_nearby = len(self._world.enemies_spotted) > 0
        throw = self._utility.consider_throw(
            bot_position=self._world.bot_position,
            map_name=self._gsi.map_name,
            phase=self._world.round_phase,
            enemies_nearby=enemies_nearby,
            pushing=pushing,
        )
        if throw:
            self._log.debug("Throwing %s toward %s", throw.grenade.value, throw.target_position)
            self._utility.use_grenade(throw.grenade)

    def _engage_nearest_enemy(self) -> None:
        """Aim at and attack the nearest visible enemy."""
        enemies = self._world.enemies_spotted
        if not enemies:
            return

        # Pick closest
        closest = min(
            enemies,
            key=lambda e: distance_3d(self._world.bot_position, e.get("position", (0, 0, 0))),
        )
        pos = closest.get("position", (0.0, 0.0, 0.0))
        head_pos = (pos[0], pos[1], pos[2] + HEAD_OFFSET_Z)

        predicted = self._predictor.predict(closest.get("id", ""), lookahead_seconds=0.1)
        aim_pos = predicted[0] if predicted else pos

        dist = distance_3d(self._world.bot_position, pos)
        target = AimTarget(
            player_id=closest.get("id", ""),
            position=aim_pos,
            head_position=head_pos,
            health=closest.get("health", 100),
            visible=True,
            distance=dist,
        )

        weapon = self._world.active_weapon or "ak47"
        aim_out = self._aim.compute_aim(
            self_position=self._world.bot_position,
            target=target,
            weapon=weapon,
        )

        if aim_out.fire:
            self._round_kills += 1
            self._log.debug(
                "Firing at enemy %s dist=%.0f p=%.1f y=%.1f",
                closest.get("id"), dist, aim_out.pitch, aim_out.yaw,
            )

    def _navigate_to(self, target: Tuple) -> None:
        """
        Update the path to *target* if needed and log the next waypoint.
        """
        current = self._world.bot_position
        if (not self._current_path or
                distance_3d(self._current_path[-1], target) > 100.0):
            self._current_path = self._pathfinder.find_path(current, target)
            self._path_index = 0

        if self._path_index < len(self._current_path):
            next_wp = self._current_path[self._path_index]
            if distance_3d(current, next_wp) < 32.0:
                self._path_index += 1
            else:
                self._log.debug("Moving toward waypoint %d: %s", self._path_index, next_wp)

    # ------------------------------------------------------------------
    # GSI callback
    # ------------------------------------------------------------------

    def _on_gsi_update(self, payload: Dict[str, Any]) -> None:
        """Called by GSIClient each time a new game-state arrives."""
        pass  # The main tick loop reads from self._gsi.state directly

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _extract_waypoints(self) -> dict:
        maps = self._map_data.get("maps", {})
        combined: dict = {}
        for mdata in maps.values():
            combined.update(mdata.get("waypoints", {}))
        return combined

    def _log_stats(self) -> None:
        s = self._learner.match_stats
        self._log.info(
            "Stats | Rounds: %d | W/L: %d/%d | K/D: %.2f",
            s.rounds_played,
            s.rounds_won,
            s.rounds_played - s.rounds_won,
            s.kd_ratio,
        )
