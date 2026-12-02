"""Storey alignment by column anchors (issue R4).

Storeys of one building are drawn side by side on the sheet; their relative position is not written anywhere.
Columns continue from storey to storey, so the translation that stacks the most columns of a storey onto the
reference storey (within a tolerance) is the alignment. With fewer than MIN_MATCH matched columns the anchor is
not trusted and the caller must fall back and ASK (no silent choice).

Pure function: the reader and the independent audit both call it with column centres that EACH of them detected
with its own code. The convention is shared, the reading is not.
"""
from __future__ import annotations

MIN_MATCH = 3


def kolon_capasi(ref: list[tuple[float, float]], cur: list[tuple[float, float]], tol: float
                 ) -> tuple[tuple[float, float], int] | None:
    """Translation t such that cur + t lands on ref for the largest number of columns.
    Returns (t, matched) with t averaged over the matched pairs, or None when fewer than MIN_MATCH match."""
    if len(ref) < MIN_MATCH or len(cur) < MIN_MATCH:
        return None
    best: tuple[int, tuple[float, float]] | None = None
    for rx, ry in ref:
        for cx, cy in cur:
            t = (rx - cx, ry - cy)
            n = sum(1 for qx, qy in cur
                    if any(abs(qx + t[0] - ax) <= tol and abs(qy + t[1] - ay) <= tol for ax, ay in ref))
            if best is None or n > best[0]:
                best = (n, t)
    if best is None or best[0] < MIN_MATCH:
        return None
    t = best[1]
    pairs = []
    for qx, qy in cur:
        m = [(ax, ay) for ax, ay in ref if abs(qx + t[0] - ax) <= tol and abs(qy + t[1] - ay) <= tol]
        if m:
            ax, ay = min(m, key=lambda a: abs(qx + t[0] - a[0]) + abs(qy + t[1] - a[1]))
            pairs.append((ax - qx, ay - qy))
    return (sum(p[0] for p in pairs) / len(pairs), sum(p[1] for p in pairs) / len(pairs)), len(pairs)
