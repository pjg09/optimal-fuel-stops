"""A lighter copy of the route geometry for the response and the map (ADR 0009, ADR 0031).

The corridor uses the full geometry (ADR 0027). The client only draws it, so the response carries
a copy simplified with Douglas-Peucker: between two kept points, the point farthest from the
straight line joining them is kept if it is farther than the tolerance, and both halves are
simplified the same way. Distances to each line are measured on an equirectangular projection
centred on that line, and computed with NumPy for all the points between its ends at once.

Plain Python with no Django imports.
"""

from __future__ import annotations

import numpy as np

from planner.corridor import METRES_PER_DEGREE

TOLERANCE_M = 50.0


def simplify(
    lat: np.ndarray, lon: np.ndarray, tolerance_m: float = TOLERANCE_M
) -> np.ndarray:
    """Indices of the points kept, in order. The first and the last are always kept."""
    keep = np.zeros(len(lat), dtype=bool)
    keep[[0, -1]] = True
    stack = [(0, len(lat) - 1)]
    while stack:
        first, last = stack.pop()
        if last - first < 2:
            continue  # no point between the two ends
        kx = np.cos(np.radians((lat[first] + lat[last]) / 2)) * METRES_PER_DEGREE
        line_x = (lon[last] - lon[first]) * kx
        line_y = (lat[last] - lat[first]) * METRES_PER_DEGREE
        x = (lon[first + 1 : last] - lon[first]) * kx
        y = (lat[first + 1 : last] - lat[first]) * METRES_PER_DEGREE
        # Where each point projects on the line, from 0 at its first end to 1 at its last end.
        t = np.clip(
            (x * line_x + y * line_y) / (line_x**2 + line_y**2 or 1.0), 0.0, 1.0
        )
        distance = np.hypot(x - t * line_x, y - t * line_y)
        farthest = int(np.argmax(distance))
        if distance[farthest] > tolerance_m:
            middle = first + 1 + farthest
            keep[middle] = True
            stack.extend(((first, middle), (middle, last)))
    return np.flatnonzero(keep)
