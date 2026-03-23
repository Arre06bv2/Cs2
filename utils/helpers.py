"""
Shared helper / math utilities.
"""
from __future__ import annotations

import math
from typing import Tuple


Vector3 = Tuple[float, float, float]


def clamp(value: float, low: float, high: float) -> float:
    """Clamp *value* between *low* and *high*."""
    return max(low, min(high, value))


def lerp(a: float, b: float, t: float) -> float:
    """Linear interpolation between *a* and *b* by factor *t* (0-1)."""
    return a + (b - a) * clamp(t, 0.0, 1.0)


def distance_3d(a: Vector3, b: Vector3) -> float:
    """Euclidean distance between two 3-D points."""
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def distance_2d(a: Vector3, b: Vector3) -> float:
    """2-D (horizontal) distance, ignoring the Z axis."""
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2)


def normalize_angle(angle: float) -> float:
    """Normalise a yaw/pitch angle to the range [-180, 180]."""
    while angle > 180.0:
        angle -= 360.0
    while angle < -180.0:
        angle += 360.0
    return angle


def angle_between(a: Vector3, b: Vector3) -> Tuple[float, float]:
    """
    Return the (pitch, yaw) in degrees from point *a* to point *b*.
    Pitch is the vertical angle; yaw is the horizontal angle.
    """
    dx = b[0] - a[0]
    dy = b[1] - a[1]
    dz = b[2] - a[2]
    horizontal = math.sqrt(dx * dx + dy * dy)
    pitch = -math.degrees(math.atan2(dz, horizontal))
    yaw = math.degrees(math.atan2(dy, dx))
    return pitch, yaw


def vector_add(a: Vector3, b: Vector3) -> Vector3:
    """Element-wise addition of two 3-D vectors."""
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def vector_scale(v: Vector3, s: float) -> Vector3:
    """Scale a 3-D vector by scalar *s*."""
    return (v[0] * s, v[1] * s, v[2] * s)


def forward_vector(pitch: float, yaw: float) -> Vector3:
    """
    Convert (pitch, yaw) angles in degrees to a normalised forward vector.
    """
    pitch_rad = math.radians(pitch)
    yaw_rad = math.radians(yaw)
    x = math.cos(pitch_rad) * math.cos(yaw_rad)
    y = math.cos(pitch_rad) * math.sin(yaw_rad)
    z = -math.sin(pitch_rad)
    return (x, y, z)


def smoothstep(t: float) -> float:
    """Smooth Hermite interpolation (3t²−2t³)."""
    t = clamp(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def random_gaussian_clamp(mean: float, std: float, low: float, high: float, rng) -> float:
    """Return a Gaussian-distributed value clamped to [low, high]."""
    return clamp(rng.gauss(mean, std), low, high)
