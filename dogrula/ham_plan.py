"""The audit's own reading of solids and openings in a raw draft plan (V7), for drafts whose walls are NOT closed polygons.

Offices draw walls three ways: closed polygons, loose LINE pairs up to the column faces, or polygons cut at every
opening. The audits used to read only closed polygons, so on the other two styles they reported failures that belonged
to the instrument. This module gives the audit a reading of its own. It does NOT reuse the reader's rules (parallel
line pairing, gap = tag width chaining); it uses a different method on the same raw file:

  solid faces     every loose line (LINE, open LWPOLYLINE) and every closed-polygon edge of a storey sheet is inked
                  (widened by SNAP_MM); the regions of the sheet between the ink are faces. A face is solid when it
                  vanishes under an erosion by half of WALL_MAX_MM and part of its boundary is a loose line (so a drawing of closed polygons reads exactly as
                  before). Before that, two kinds of loose lines are set aside: lines with a free end (grid axes run
                  past the building, door leaves end in the room) and flights (>= 3 parallel lines of equal length at
                  an equal spacing within STAIR_SPACING_MM: tread strips would otherwise be thin faces).
  openings        (a) a tagged polygon inside another polygon (>= 95 % of its area) — the rule for polygon walls, kept
                      exactly as it was;
                  (b) line walls: a tagged rectangle whose two LONG sides lie on loose lines (the wall faces run on
                      across the opening);
                  (c) cut walls: a tagged rectangle whose two SHORT sides lie on other solids and whose long sides are
                      free (a glazing rectangle in the gap);
                  (d) cut walls, door with no rectangle: a swing ARC centred on a corner of a solid; the gap is the
                      rectangle spanned by the arc radius along the wall and the jamb edge at that corner, and the far
                      jamb must be solid.
                  (b)-(d) also need the nearest door/window tag within TAG_NEAR_MM to state the opening's width within
                  TAG_WIDTH_AGREE_MM, so a 30x60 column between two walls is not taken for a window.

SHARED with the pipeline (declarations, not readings): a wall is at most WALL_MAX_MM thick (the reader's line-pair
band ends at the same number) and a door/window tag "K1 90/210" states width/height in cm. A drawing that breaks
either would mislead reader and audit the same way.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union
from shapely.strtree import STRtree

WALL_MAX_MM = 600.0
SNAP_MM = 1.0
STAIR_SPACING_MM = 400.0
PARALLEL_DEG = 0.2
EQUAL_LEN_MM = 1.0
COVER = 0.9            # share of a side that must lie on a line / a solid
FREE = 0.1             # share of a side that may touch a solid and still count as free
ELONGATED = 1.2        # an opening's long side is at least this many times its depth
TAG_NEAR_MM = 2000.0
TAG_WIDTH_AGREE_MM = 5.0
# door/window tag: TYPE(W/H) or TYPE W/H in cm, TYPE K/P/F (shared convention with the reader, audits.md)
_W = r"(\d+(?:[.,]\d+)?)\s*[/xX×]\s*(\d+(?:[.,]\d+)?)"
_TAG = re.compile(r"^\s*([KPF])\s*\d*\s*(?:\(\s*" + _W + r"\s*\)|\s" + _W + r")\s*$", re.I)


@dataclass
class Opening:
    poly: Polygon
    kind: str          # "K" door, "P" window
    rule: str          # a / b / c / d


@dataclass
class RawStorey:
    frame: Polygon
    polys: list[Polygon]                                   # closed polygons inside the frame (as drawn)
    faces: list[Polygon] = field(default_factory=list)     # solid faces read from loose lines
    gaps: list[Polygon] = field(default_factory=list)      # door gaps found from swing arcs (rule d)
    openings: list[Opening] = field(default_factory=list)  # rules b-d (rule a stays in denetim.py, unchanged)


def _segments(msp) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    out = []
    for e in msp.query("LINE"):
        a, b = (e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)
        if a != b:
            out.append((a, b))
    for e in msp.query("LWPOLYLINE"):
        if e.closed:
            continue
        pts = [(float(x), float(y)) for x, y in e.get_points("xy")]
        out += [(p, q) for p, q in zip(pts[:-1], pts[1:]) if p != q]
    return out


def _flights(segs, unit) -> set[int]:
    """Indices of segments in a flight: >= 3 parallel lines of equal length, side by side at spacings
    <= STAIR_SPACING_MM, their starts aligned."""
    def key(s):
        (ax, ay), (bx, by) = s
        ang = math.degrees(math.atan2(by - ay, bx - ax)) % 180.0
        return ang, math.hypot(bx - ax, by - ay) * unit
    ks = [key(s) for s in segs]
    out: set[int] = set()
    order = sorted(range(len(segs)), key=lambda i: (ks[i][0], ks[i][1]))
    groups: list[list[int]] = []
    for i in order:
        for g in groups:
            j = g[0]
            da = abs(ks[i][0] - ks[j][0]); da = min(da, 180.0 - da)
            if da <= PARALLEL_DEG and abs(ks[i][1] - ks[j][1]) <= EQUAL_LEN_MM:
                g.append(i)
                break
        else:
            groups.append([i])
    for g in groups:
        if len(g) < 3:
            continue
        ang = math.radians(ks[g[0]][0])
        tx, ty = math.cos(ang), math.sin(ang)
        def proj(i, tx=tx, ty=ty):
            (ax, ay), (bx, by) = segs[i]
            s0, s1 = sorted((ax * tx + ay * ty, bx * tx + by * ty))
            return (-ax * ty + ay * tx) * unit, s0 * unit, s1 * unit
        rows = sorted((proj(i), i) for i in g)
        run = [rows[0]]
        for r in rows[1:] + [None]:
            if r is not None and r[0][0] - run[-1][0][0] <= STAIR_SPACING_MM and abs(r[0][1] - run[-1][0][1]) <= EQUAL_LEN_MM:
                run.append(r)
                continue
            if len(run) >= 3:
                out.update(i for _, i in run)
            if r is not None:
                run = [r]
    return out


def _attached(segs: list[LineString], rings: list[LineString], tol: float) -> list[LineString]:
    """Drop loose lines with a free end, repeatedly (a line left free by a dropped one goes too)."""
    keep = list(segs)
    while True:
        geoms = keep + rings
        tree = STRtree(geoms)
        nxt = []
        for k, s in enumerate(keep):
            ok = True
            for end in (Point(s.coords[0]), Point(s.coords[-1])):
                near = tree.query(end.buffer(tol))
                if not any(j != k and geoms[j].distance(end) <= tol for j in near):
                    ok = False
                    break
            if ok:
                nxt.append(s)
        if len(nxt) == len(keep):
            return keep
        keep = nxt


def _solid_faces(loose: list[LineString], rings: list[LineString], unit: float, frame: Polygon) -> list[Polygon]:
    """Regions of the sheet left between the INK of the lines (every line and polygon edge widened by SNAP_MM): a gap
    of up to 2 x SNAP_MM between a line end and the edge it stops at is closed by the ink itself, without snapping or
    noding. A region that vanishes under an erosion by half of WALL_MAX_MM is solid; it is grown back by SNAP_MM with
    mitre corners, which restores a rectangle exactly. Exact noding was tried first and dropped (DENENDİ-ELENDİ, messy
    seed 7 case 23): GEOS snap moves ends onto vertices only, overshoots ran along flush column faces, and polygonize
    silently drops rings that touch themselves where a jittered window corner sits on a wall line; each lost a wall."""
    if not loose:
        return []
    tol = SNAP_MM / unit
    ink = unary_union([g.buffer(tol, cap_style=2, join_style=2) for g in loose + rings])
    loose_ink = unary_union(loose).buffer(2.0 * tol)
    out = []
    free = frame.difference(ink)
    for r in getattr(free, "geoms", [free]):
        if r.geom_type != "Polygon" or r.area <= 0:
            continue
        if not r.buffer(-(WALL_MAX_MM / 2.0 / unit - tol)).is_empty:
            continue
        if r.exterior.intersection(loose_ink).length * unit < SNAP_MM:
            continue
        out.append(r.buffer(tol, join_style=2, mitre_limit=10.0))
    return out


def _rect_sides(h: Polygon):
    """-> (long sides, short sides, long length, short length) of a 4-vertex polygon, or None."""
    pts = list(h.exterior.coords)[:-1]
    if len(pts) != 4 or abs(h.minimum_rotated_rectangle.area - h.area) > 0.01 * h.area:
        return None
    sides = [LineString([pts[i], pts[(i + 1) % 4]]) for i in range(4)]
    sides.sort(key=lambda s: -s.length)
    return sides[:2], sides[2:], sides[0].length, sides[2].length


def _cover(side: LineString, geom, tol: float) -> float:
    if geom is None or geom.is_empty:
        return 0.0
    return side.intersection(geom.buffer(tol)).length / side.length


def _tag_for(c: Point, tags, unit) -> tuple[str, float, int] | None:
    """-> (kind, width mm, tag index) of the nearest tag within TAG_NEAR_MM."""
    if not tags:
        return None
    k = min(range(len(tags)), key=lambda i: tags[i][0].distance(c))
    p, kind, w_cm = tags[k]
    return (kind, w_cm * 10.0, k) if p.distance(c) * unit <= TAG_NEAR_MM else None


def read_storeys(doc, unit: float, frames: list[Polygon], polys_per_frame: list[list[Polygon]]) -> list[RawStorey]:
    msp = doc.modelspace()
    tol = SNAP_MM / unit
    tags = []
    for e in msp.query("TEXT"):
        m = _TAG.match(e.dxf.text or "")
        if m:
            w = m.group(2) if m.group(2) is not None else m.group(4)
            tags.append((Point(e.dxf.insert.x, e.dxf.insert.y), m.group(1).upper(), float(w.replace(",", "."))))
    segs_all = _segments(msp)
    arcs = list(msp.query("ARC"))
    out = []
    for fr, polys in zip(frames, polys_per_frame):
        segs = [s for s in segs_all if fr.contains(Point(s[0])) and fr.contains(Point(s[1]))]
        stair = _flights(segs, unit)
        lines = [LineString(s) for i, s in enumerate(segs) if i not in stair]
        rings = [LineString(p.exterior.coords) for p in polys]
        loose = _attached(lines, rings, tol)
        st = RawStorey(frame=fr, polys=polys, faces=_solid_faces(loose, rings, unit, fr))
        loose_u = unary_union(loose) if loose else None
        cands: list[tuple[int, Opening]] = []
        # (b) / (c): tagged rectangles in line walls / cut walls
        for h in polys:
            rs = _rect_sides(h)
            if rs is None:
                continue
            longs, shorts, L, S = rs
            if S <= 0 or L < ELONGATED * S or S * unit > WALL_MAX_MM:
                continue
            tag = _tag_for(h.centroid, tags, unit)
            if tag is None or abs(tag[1] - L * unit) > TAG_WIDTH_AGREE_MM:
                continue
            others = unary_union([g.exterior for g in polys if g is not h] + ([loose_u] if loose_u is not None else []))
            if loose_u is not None and all(_cover(s, loose_u, tol) >= COVER for s in longs):
                cands.append((tag[2], Opening(h, tag[0], "b")))
            elif all(_cover(s, others, tol) >= COVER for s in shorts) and all(_cover(s, others, tol) <= FREE for s in longs):
                cands.append((tag[2], Opening(h, tag[0], "c")))
        # (d): door gaps from swing arcs centred on a solid corner
        solids = [g for g in polys] + st.faces
        for a in arcs:
            c = (a.dxf.center.x, a.dxf.center.y)
            if not fr.contains(Point(c)):
                continue
            sweep = (a.dxf.end_angle - a.dxf.start_angle) % 360.0
            if abs(sweep - 90.0) > 1.0:
                continue
            r = a.dxf.radius
            tag = _tag_for(Point(c), tags, unit)
            if tag is None or tag[0] != "K" or abs(tag[1] - r * unit) > TAG_WIDTH_AGREE_MM:
                continue
            gap = _arc_gap(c, r, math.radians(a.dxf.start_angle), math.radians(a.dxf.end_angle), solids, tol, unit)
            if gap is not None:
                cands.append((tag[2], Opening(gap, "K", "d")))
        # one tag, one opening: a tag goes to the nearest candidate (a wall piece as long as the window next to it
        # passes every other test; measured, broken_walls dev case 5)
        best: dict[int, Opening] = {}
        for k, o in cands:
            if k not in best or o.poly.centroid.distance(tags[k][0]) < best[k].poly.centroid.distance(tags[k][0]):
                best[k] = o
        st.openings = list(best.values())
        st.gaps = [o.poly for o in st.openings if o.rule == "d"]
        out.append(st)
    return out


def _arc_gap(c, r, a0, a1, solids, tol, unit) -> Polygon | None:
    """The door gap of a swing arc centred on a solid's corner: along = the arc direction whose opposite is that
    corner's wall-face edge; depth = the corner's other edge (the jamb), at most WALL_MAX_MM; the far jamb must be solid."""
    dirs = [(math.cos(a0), math.sin(a0)), (math.cos(a1), math.sin(a1))]
    cp = Point(c)
    for g in solids:
        pts = list(g.exterior.coords)[:-1]
        for i, p in enumerate(pts):
            if Point(p).distance(cp) > tol:
                continue
            edges = [(pts[i - 1][0] - p[0], pts[i - 1][1] - p[1]), (pts[(i + 1) % len(pts)][0] - p[0], pts[(i + 1) % len(pts)][1] - p[1])]
            for k, (ux, uy) in enumerate(dirs):
                face = next((e for e in edges if _dot(_unit(e), (-ux, -uy)) > 0.9999), None)
                if face is None:
                    continue
                vx, vy = dirs[1 - k]
                jamb = next((e for e in edges if abs(_dot(_unit(e), (vx, vy))) > 0.9999), None)
                if jamb is None or math.hypot(*jamb) * unit > WALL_MAX_MM:
                    continue
                gap = Polygon([c, (c[0] + ux * r, c[1] + uy * r), (c[0] + ux * r + jamb[0], c[1] + uy * r + jamb[1]),
                               (c[0] + jamb[0], c[1] + jamb[1])])
                far = LineString([(c[0] + ux * r, c[1] + uy * r), (c[0] + ux * r + jamb[0], c[1] + uy * r + jamb[1])])
                others = unary_union([s.exterior for s in solids if s is not g])
                # the gap is empty: at most FREE of it overlaps a solid (an absolute 1 mm2 failed on 0.1 mm noise, where
                # a jamb's jitter alone overlaps ~20 mm2; measured, messy seed 7)
                if _cover(far, others, tol) >= COVER and gap.intersection(unary_union(solids)).area <= FREE * gap.area:
                    return gap
    return None


def _unit(v):
    n = math.hypot(*v)
    return (v[0] / n, v[1] / n) if n else (0.0, 0.0)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1]
