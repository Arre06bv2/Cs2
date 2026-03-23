"""
Game State Integration (GSI) Client.

Receives HTTP POST updates from CS2's GSI system and exposes the latest
game-state snapshot to the rest of the bot via a thread-safe property.
"""
from __future__ import annotations

import json
import logging
import threading
from typing import Any, Callable, Dict, Optional

from flask import Flask, request


class GSIClient:
    """
    Lightweight HTTP server that listens for CS2 GSI payloads.

    CS2 sends a JSON POST to ``http://<host>:<port>/`` on every game-state
    change when a ``gamestate_integration_*.cfg`` file is present in the
    CS2 ``cfg`` folder.

    Parameters
    ----------
    host:
        IP address the server listens on. Use ``"0.0.0.0"`` to accept all
        interfaces or ``"127.0.0.1"`` for localhost only.
    port:
        TCP port (must match the ``uri`` in the GSI config file).
    auth_token:
        If non-empty, every incoming payload must contain a matching
        ``auth.token`` field or it will be rejected with HTTP 403.
    on_update:
        Optional callback invoked with the parsed game-state dict each
        time a valid payload arrives.
    logger:
        Logger instance.  A default one is created if *None*.
    """

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 3000,
        auth_token: str = "",
        on_update: Optional[Callable[[Dict[str, Any]], None]] = None,
        logger: Optional[logging.Logger] = None,
    ) -> None:
        self._host = host
        self._port = port
        self._auth_token = auth_token
        self._on_update = on_update
        self._log = logger or logging.getLogger(__name__)

        self._state: Dict[str, Any] = {}
        self._lock = threading.Lock()
        self._server_thread: Optional[threading.Thread] = None
        self._running = False

        self._app = Flask(__name__)
        self._app.logger.disabled = True  # silence Flask request logs
        logging.getLogger("werkzeug").setLevel(logging.ERROR)

        self._app.add_url_rule("/", "gsi_update", self._handle_update, methods=["POST"])

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    @property
    def state(self) -> Dict[str, Any]:
        """Return a shallow copy of the current game-state snapshot."""
        with self._lock:
            return dict(self._state)

    def get(self, *keys: str, default: Any = None) -> Any:
        """
        Safely traverse the nested game-state dict using dot-separated
        keys, e.g. ``client.get("player", "state", "health")``.
        """
        with self._lock:
            node = self._state
            for key in keys:
                if not isinstance(node, dict):
                    return default
                node = node.get(key, default)
                if node is default:
                    return default
            return node

    def start(self) -> None:
        """Start the GSI HTTP server in a background daemon thread."""
        if self._running:
            return
        self._running = True
        self._server_thread = threading.Thread(
            target=self._run_server, daemon=True, name="GSIServer"
        )
        self._server_thread.start()
        self._log.info("GSI server started on %s:%d", self._host, self._port)

    def stop(self) -> None:
        """Signal the server to stop (best-effort for Flask dev server)."""
        self._running = False
        self._log.info("GSI server stopping")

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _run_server(self) -> None:
        self._app.run(
            host=self._host,
            port=self._port,
            debug=False,
            use_reloader=False,
            threaded=True,
        )

    def _handle_update(self):
        """Flask route handler for incoming GSI payloads."""
        try:
            payload: Dict[str, Any] = request.get_json(force=True, silent=True) or {}
        except Exception:  # pylint: disable=broad-except
            return ("Bad request", 400)

        # Validate auth token when configured
        if self._auth_token:
            token = payload.get("auth", {}).get("token", "")
            if token != self._auth_token:
                self._log.warning("GSI: rejected payload with invalid auth token")
                return ("Forbidden", 403)

        with self._lock:
            self._state = payload

        if self._on_update:
            try:
                self._on_update(payload)
            except Exception as exc:  # pylint: disable=broad-except
                self._log.error("GSI on_update callback error: %s", exc)

        return ("OK", 200)

    # ------------------------------------------------------------------
    # Convenience accessors
    # ------------------------------------------------------------------

    @property
    def player_health(self) -> int:
        return int(self.get("player", "state", "health", default=0))

    @property
    def player_armor(self) -> int:
        return int(self.get("player", "state", "armor", default=0))

    @property
    def player_team(self) -> str:
        return str(self.get("player", "team", default=""))

    @property
    def player_position(self):
        raw = self.get("player", "position", default="0, 0, 0")
        try:
            parts = [float(x) for x in str(raw).split(",")]
            return tuple(parts[:3]) if len(parts) >= 3 else (0.0, 0.0, 0.0)
        except ValueError:
            return (0.0, 0.0, 0.0)

    @property
    def player_facing(self):
        """Return (pitch, yaw) in degrees."""
        raw = self.get("player", "forward", default="0, 0, 0")
        try:
            parts = [float(x) for x in str(raw).split(",")]
            return tuple(parts[:2]) if len(parts) >= 2 else (0.0, 0.0)
        except ValueError:
            return (0.0, 0.0)

    @property
    def round_phase(self) -> str:
        return str(self.get("round", "phase", default=""))

    @property
    def bomb_state(self) -> str:
        return str(self.get("round", "bomb", default=""))

    @property
    def map_name(self) -> str:
        return str(self.get("map", "name", default=""))

    @property
    def player_money(self) -> int:
        return int(self.get("player", "state", "money", default=0))

    @property
    def active_weapon(self) -> str:
        weapons: dict = self.get("player", "weapons", default={})
        for _, wdata in weapons.items():
            if isinstance(wdata, dict) and wdata.get("state") == "active":
                return str(wdata.get("name", ""))
        return ""

    @property
    def active_weapon_ammo(self) -> int:
        weapons: dict = self.get("player", "weapons", default={})
        for _, wdata in weapons.items():
            if isinstance(wdata, dict) and wdata.get("state") == "active":
                return int(wdata.get("ammo_clip", 0))
        return 0

    def get_all_players(self) -> Dict[str, Any]:
        """Return the ``allplayers`` section of the game state."""
        return dict(self.get("allplayers", default={}))

    def get_map_round_wins(self) -> Dict[str, str]:
        """Return round win history from the map section."""
        return dict(self.get("map", "round_wins", default={}))
