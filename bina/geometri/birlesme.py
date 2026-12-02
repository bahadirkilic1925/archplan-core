"""Wall ends seated on the element they abut (issue V6).

A wall is a rectangle in its own axis. On a noisy or rotated draft its end face is a few hundredths of a degree off
the face of the column or wall it stops at, and the model's coordinates are quantised to 0.1 mm. Together these leave
wedge-shaped slits (0.0001-0.07 mm measured on the examples) at junctions: no area to speak of, but the wall union
then has fewer holes than rooms and its topology is wrong.

Two polygons on slanted lines cannot share an edge exactly after 0.1 mm quantisation, so a shared edge is not the
fix. Instead each end corner of a wall that lies within JOIN_SNAP_MM of a neighbour, measured ALONG the wall's own
axis, is moved onto the neighbour's boundary and then OVERLAP_MM further in. The overlap lies inside the neighbour, so
the union's outline does not move; only the slit closes. Corners move along the wall axis only, by at most
JOIN_SNAP_MM + OVERLAP_MM, and never if the end is free or the corner already lies on the neighbour's face
(drawings without slits are left exactly as read).
"""
from __future__ import annotations

import math

from shapely.geometry import LineString, Point, Polygon

JOIN_SNAP_MM = 0.5    # largest end gap treated as drafting noise (measured slits: <= 0.07 mm); well below the 1 mm threshold
OVERLAP_MM = 0.1      # one quantum of the model grid: after rounding the corner is still inside the neighbour
TOUCH_MM = 1e-9       # closer than this a corner is on the face already (clean drawings stay exactly as read)


def _axis(p: Polygon) -> tuple[float, float]:
    c = list(p.exterior.coords)[:-1]
    e = max(((c[i], c[(i + 1) % 4]) for i in range(4)), key=lambda ab: math.dist(*ab))
    L = math.dist(*e)
    return (e[1][0] - e[0][0]) / L, (e[1][1] - e[0][1]) / L


def seat_wall_ends(walls: list[Polygon], others: list[Polygon], snap: float = JOIN_SNAP_MM,
                   overlap: float = OVERLAP_MM) -> tuple[list[Polygon], int]:
    """-> (walls with seated ends, number of corners moved). `others` = columns; every wall is also a neighbour of
    the others. Non-rectangles are returned unchanged."""
    out, moved = [], 0
    for i, w in enumerate(walls):
        pts = list(w.exterior.coords)[:-1]
        if len(pts) != 4:
            out.append(w); continue
        tx, ty = _axis(w)
        cu = w.centroid.x * tx + w.centroid.y * ty
        nbrs = [n for j, n in enumerate(walls) if j != i] + list(others)
        nbrs = [n for n in nbrs if n.distance(w) <= snap]
        new = []
        for x, y in pts:
            u = x * tx + y * ty
            sx, sy = (tx, ty) if u > cu else (-tx, -ty)          # outward along the wall axis at this end
            best = None
            for n in nbrs:
                if n.contains(Point(x, y)):
                    best = None; break                           # already inside a neighbour: nothing to close
                ray = LineString([(x, y), (x + sx * snap, y + sy * snap)])
                hit = ray.intersection(n.exterior)
                for g in getattr(hit, "geoms", [hit]):
                    if g.is_empty:
                        continue
                    for hx, hy in getattr(g, "coords", []):
                        s = (hx - x) * sx + (hy - y) * sy
                        if best is None or s < best:
                            best = s
            if best is not None and best > TOUCH_MM:   # a corner already ON the neighbour's face stays put: clean
                new.append((x + sx * (best + overlap), y + sy * (best + overlap)))
                moved += 1
            else:
                new.append((x, y))
        out.append(Polygon(new) if new != pts else w)
    return out, moved
