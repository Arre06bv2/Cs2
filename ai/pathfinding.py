"""
A* pathfinding algorithm on a waypoint graph.

The map_data.json supplies named waypoints; we build a complete graph
(every node connected to every other), weight edges by Euclidean
distance, and run A*.
"""
from __future__ import annotations

import heapq
import logging
import math
from typing import Dict, List, Optional, Tuple

from utils.helpers import distance_3d


Vector3 = Tuple[float, float, float]


class AStarPathfinder:
    """
    Waypoint-graph A* pathfinder.

    Parameters
    ----------
    waypoints:
        A dict mapping waypoint name → [x, y, z].
    adjacency:
        Optional dict mapping name → list[name] for explicit edge
        definitions.  If omitted, a fully-connected graph is used.
    logger:
        Optional logger.
    """

    def __init__(
        self,
        waypoints: Dict[str, List[float]],
        adjacency: Optional[Dict[str, List[str]]] = None,
        logger: Optional[logging.Logger] = None,
    ) -> None:
        self._log = logger or logging.getLogger(__name__)
        self._waypoints: Dict[str, Vector3] = {
            k: (float(v[0]), float(v[1]), float(v[2]))
            for k, v in waypoints.items()
        }
        # Build adjacency (fully connected if not specified)
        self._adj: Dict[str, List[str]] = adjacency or {
            name: [n for n in self._waypoints if n != name]
            for name in self._waypoints
        }

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def find_path(
        self,
        start: Vector3,
        goal: Vector3,
    ) -> List[Vector3]:
        """
        Find the shortest path from *start* to *goal* through the
        waypoint graph.

        Returns an ordered list of waypoint positions (not including
        *start* itself, but including *goal*).  Returns an empty list
        if no path is found.
        """
        if not self._waypoints:
            return [goal]

        start_node = self._nearest_waypoint(start)
        goal_node = self._nearest_waypoint(goal)

        if start_node == goal_node:
            return [goal]

        path_nodes = self._astar(start_node, goal_node)
        if not path_nodes:
            self._log.debug("A* found no path from %s to %s", start_node, goal_node)
            return [goal]

        # Convert node names back to positions and append the true goal
        result: List[Vector3] = [self._waypoints[n] for n in path_nodes]
        result.append(goal)
        return result

    def nearest_waypoint_name(self, position: Vector3) -> str:
        return self._nearest_waypoint(position)

    # ------------------------------------------------------------------
    # Internal A* implementation
    # ------------------------------------------------------------------

    def _astar(self, start: str, goal: str) -> List[str]:
        open_set: List[Tuple[float, str]] = []
        heapq.heappush(open_set, (0.0, start))

        came_from: Dict[str, Optional[str]] = {start: None}
        g_score: Dict[str, float] = {start: 0.0}

        while open_set:
            _, current = heapq.heappop(open_set)
            if current == goal:
                return self._reconstruct(came_from, current)

            for neighbour in self._adj.get(current, []):
                tentative_g = g_score[current] + self._edge_cost(current, neighbour)
                if tentative_g < g_score.get(neighbour, math.inf):
                    came_from[neighbour] = current
                    g_score[neighbour] = tentative_g
                    f = tentative_g + self._heuristic(neighbour, goal)
                    heapq.heappush(open_set, (f, neighbour))
        return []

    def _heuristic(self, a: str, b: str) -> float:
        return distance_3d(self._waypoints[a], self._waypoints[b])

    def _edge_cost(self, a: str, b: str) -> float:
        return distance_3d(self._waypoints[a], self._waypoints[b])

    def _nearest_waypoint(self, pos: Vector3) -> str:
        return min(
            self._waypoints,
            key=lambda name: distance_3d(pos, self._waypoints[name]),
        )

    @staticmethod
    def _reconstruct(came_from: Dict[str, Optional[str]], current: str) -> List[str]:
        path: List[str] = []
        while current is not None:
            path.append(current)
            current = came_from[current]
        path.reverse()
        return path
