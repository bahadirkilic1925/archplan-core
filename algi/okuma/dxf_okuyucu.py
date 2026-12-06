"""Standalone, geometry-first DXF floor-plan reader.

DXF -> reader dictionary (the input format of `algi.a1.adaptor.cevir`) + open questions.

Principles (see README):
  * Layer names are NOT used to classify entities. Classification is geometric:
      - frame (pafta)  : closed polygon that contains the centroids of >= 3 other polygons
      - wall           : elongated polygon (aspect >= WALL_MIN_ASPECT) not contained in another wall
      - opening        : elongated polygon lying inside a wall (door / window cut drawn over the wall)
      - column         : compact polygon of column size; a non-square one only if its short side is not a wall thickness
  * Drawing unit is inferred from wall thickness and cross-checked with $INSUNITS;
    disagreement becomes a question, never a silent pick.
  * Text is only a *prior*: it names rooms, gives floor numbers from sheet titles and the
    door/window type + size from tags such as "K1(90/210)" or "K1 90/210" (cm). It never removes geometry.
  * Anything the drawing does not state (window sill height, storey alignment) is returned
    as a question (`Soru`) — the model is never filled with an invented value.

Scope (v0): closed LWPOLYLINE / POLYLINE geometry and TEXT/MTEXT. Line-pair walls, blocks
and hatches are on the roadmap.
"""
from __future__ import annotations

import math
import re
import statistics
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import ezdxf
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

from bina.geometri.hizalama import kolon_capasi
from bina.sema import Soru

WALL_MIN_ASPECT = 2.5
COLUMN_SQUARE_ASPECT = 1.2                 # below this a compact rectangle is a column whatever its width
STUB_THICKNESS_AGREE_MM = 5.0              # a compact rectangle as thick as the drawing's walls is a wall stub
COLUMN_MAX_SIDE_MM = 1200.0
WALL_THICKNESS_MM = (80.0, 600.0)        # plausible wall thickness band used for unit inference
OPENING_INSIDE_RATIO = 0.95              # share of an opening's area that must lie inside walls
TAG_MAX_DIST_MM = 2000.0                 # door/window tag search radius
_EPS = 1e-6                              # drawing units. An opening as deep as its wall shares both long edges with it;
                                         # on a rotated drawing GEOS can return a ZERO intersection for such near-coincident
                                         # rectangles (measured: benchmark rot_30, case 213). Growing the host by a negligible
                                         # epsilon makes the overlap test robust without changing any geometry.
_UNITS_MM = {4: 1.0, 5: 10.0, 6: 1000.0}  # $INSUNITS: mm, cm, m
# Face-line regularisation (issue R5). Parallel faces closer than this are ONE drafted line drawn with noise.
# Must stay far below the smallest real offset between distinct lines (plaster 20-25 mm, frame 40 mm).
FACE_CLUSTER_MM = 2.0
AXIS_SNAP_DEG = 1.0                       # a rectangle within this of the storey's dominant axes is regularised
TAG_WIDTH_AGREE_MM = 5.0                  # written opening width vs drawn width: agree -> the WRITTEN value is used
                                          # (a written dimension outranks the drawing); disagree -> CONFLICT question
# Door/window tag (shared convention with the audit, docs/benchmark/audits.md): TYPE(W/H) or TYPE W/H, in cm, the
# separator "/", "x" or "×". TYPE is K (door), P (window) or F (glazed door/window, kind not stated) with an optional
# number. Measured on 24 real drafts (6 Dec 2026): 1,093 typed tags, 1,040 of them TYPE(W/H); the old rule
# (TYPE W/H only) read 15. Other prefixes in the same form are structural (PZ/PB shear walls, SZ...) and a bare W/H is
# a COLUMN size, so neither is a door/window tag (a whitelist: an unknown family is never taken for an opening).
_W = r"(\d+(?:[.,]\d+)?)\s*[/xX×]\s*(\d+(?:[.,]\d+)?)"
_TAG = re.compile(r"^\s*([KPF])\s*\d*\s*(?:\(\s*" + _W + r"\s*\)|\s" + _W + r")\s*$", re.I)


def _tag(text: str) -> tuple[str, float, float] | None:
    """-> (type letter, width cm, height cm) of a door/window tag, else None."""
    m = _TAG.match(text or "")
    if not m:
        return None
    w, h = (m.group(2), m.group(3)) if m.group(2) is not None else (m.group(4), m.group(5))
    return m.group(1).upper(), float(w.replace(",", ".")), float(h.replace(",", "."))
_AREA = re.compile(r"^\s*\d+(?:[.,]\d+)?\s*m(²|2)\s*$", re.I)
_TITLE = re.compile(r"PLAN", re.I)

# Name-based BASELINE (for the ablation benchmark only; the product never uses it). A reasonable dictionary of
# Turkish / English / AIA layer prefixes, matched case-insensitively at the start of the layer name.
NAME_BASELINE = {"wall": ("DUVAR", "DUV", "WALL", "A-WALL"), "column": ("KOLON", "COLUMN", "S-COL"),
                 "opening": ("KAPI", "PENCERE", "DOOR", "WINDOW", "A-DOOR", "A-GLAZ"),
                 "frame": ("CERCEVE", "ÇERÇEVE", "FRAME", "PAFTA", "BORDER")}


@dataclass
class _Poly:
    pts: list[tuple[float, float]]
    geom: Polygon
    kind: str = ""
    sides: tuple[float, float] = (0.0, 0.0)   # (short, long) of the minimum rotated rectangle
    angle: float = 0.0                         # direction of the long side, degrees [0, 180)
    layer: str = ""
    from_lines: bool = False                   # rebuilt from a pair of loose LINEs (issue R1)
    sep: float = 0.0                           # from_lines: distance between the two lines (the wall thickness)


@dataclass
class _Text:
    text: str
    x: float
    y: float
    stair: bool = False                        # a step number taken by a stair run (not a room name)


@dataclass
class _StairRun:
    """Riser lines of one straight flight, in drawing units, ordered across the run (G1)."""
    lines: list[tuple[tuple[float, float], tuple[float, float]]]
    up: bool | None = None                     # True: the order above runs bottom -> top; None: not settled
    goes_on: bool = False                      # step number N+1 stands near: the stair continues past this run


@dataclass
class ReadResult:
    sozluk: dict
    sorular: list[Soru] = field(default_factory=list)
    rapor: dict = field(default_factory=dict)


def _rect_metrics(g: Polygon) -> tuple[tuple[float, float], float]:
    r = g.minimum_rotated_rectangle
    c = list(r.exterior.coords)[:4]
    e1 = (c[1][0] - c[0][0], c[1][1] - c[0][1])
    e2 = (c[2][0] - c[1][0], c[2][1] - c[1][1])
    l1, l2 = math.hypot(*e1), math.hypot(*e2)
    long_e = e1 if l1 >= l2 else e2
    ang = math.degrees(math.atan2(long_e[1], long_e[0])) % 180.0
    return (min(l1, l2), max(l1, l2)), ang


LINE_PARALLEL_DEG = 0.5                    # two lines closer than this in direction are parallel
LINE_MIN_OVERLAP = 0.5                     # projected overlap / LONGER line, for a wall-face pair
LINE_PAIR_THICKNESS_MM = (50.0, 600.0)     # a line pair is a wall only if its separation is a wall thickness


def _rects_from_lines(segs: list[tuple[tuple[float, float], tuple[float, float], str]]) -> list[_Poly]:
    """Wall bodies from loose LINEs (issue R1). Unit-free and name-free.

    Candidate pairs: parallel lines whose projections overlap by >= LINE_MIN_OVERLAP of the shorter one. Pairs are
    accepted greedily from the smallest separation up, each line used once; the body is the overlap interval times
    the separation. End-closing lines pair with each other and rebuild a body that already exists: those duplicates
    (>= 95 % area overlap) are dropped."""
    L = []
    for a, b, layer in segs:
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy)
        if n <= 0:
            continue
        ang = math.degrees(math.atan2(dy, dx)) % 180.0
        L.append((a, b, n, ang, layer))
    cands = []
    for i in range(len(L)):
        a1, b1, n1, g1, _ = L[i]
        tx, ty = (b1[0] - a1[0]) / n1, (b1[1] - a1[1]) / n1
        for j in range(i + 1, len(L)):
            a2, b2, n2, g2, _ = L[j]
            d = abs(g1 - g2); d = min(d, 180.0 - d)
            if d > LINE_PARALLEL_DEG:
                continue
            u1 = (0.0, n1)
            u2 = sorted(((a2[0] - a1[0]) * tx + (a2[1] - a1[1]) * ty, (b2[0] - a1[0]) * tx + (b2[1] - a1[1]) * ty))
            lo, hi = max(u1[0], u2[0]), min(u1[1], u2[1])
            # relative to the LONGER line: a structural grid line runs past the building and must not pair with a
            # short wall face it happens to lie next to (benchmark `clutter`: grid lines through column centres)
            if hi - lo < LINE_MIN_OVERLAP * max(n1, n2):
                continue
            sep = ((a2[0] - a1[0]) * -ty + (a2[1] - a1[1]) * tx)
            if abs(sep) <= 0:
                continue
            cands.append((abs(sep), i, j, lo, hi, sep, tx, ty))
    cands.sort(key=lambda c: c[0])
    used: set[int] = set()
    out: list[_Poly] = []
    for _, i, j, lo, hi, sep, tx, ty in cands:
        if i in used or j in used:
            continue
        a = L[i][0]
        nx, ny = -ty, tx
        pts = [(a[0] + tx * lo, a[1] + ty * lo), (a[0] + tx * hi, a[1] + ty * hi),
               (a[0] + tx * hi + nx * sep, a[1] + ty * hi + ny * sep), (a[0] + tx * lo + nx * sep, a[1] + ty * lo + ny * sep)]
        g = Polygon(pts)
        if not g.is_valid or g.area <= 0:
            continue
        if any(o.geom.intersection(g).area >= 0.95 * min(o.geom.area, g.area) for o in out):
            used.update((i, j))
            continue
        used.update((i, j))
        sides, ang = _rect_metrics(g)
        out.append(_Poly(pts, g, sides=sides, angle=ang, layer=L[i][4], from_lines=True, sep=abs(sep)))
    return out


STAIR_MIN_RISERS = 4                       # fewer parallel lines are not taken as a flight
STAIR_REL_TOL = 0.02                       # equal length, equal spacing, aligned ends: relative to length / spacing
STAIR_GOING_PER_WIDTH = (0.1, 0.6)         # spacing / line length of a flight (e.g. 280 / 1000); unit-free
STAIR_NOSING_PER_GOING = 0.25              # a twin line this close (relative to the going) is the tread's nosing
STAIR_GOES_ON_PER_WIDTH = 2.0              # number N+1 within this many line lengths of the run: the stair goes on
_STEP_NO = re.compile(r"^\s*(\d{1,2})\s*$")


def _stair_runs(segs: list[tuple[tuple[float, float], tuple[float, float], str]], texts: list[_Text],
                polys: Sequence[_Poly] = ()) -> tuple[list[_StairRun], list[tuple[tuple[float, float], tuple[float, float], str]]]:
    """Riser lines of straight flights (G1), by geometry only: >= STAIR_MIN_RISERS loose lines that are parallel, of
    equal length, with aligned ends and equal spacing, the spacing a step's going for that length. Wall faces drawn
    as lines come in pairs with unequal gaps and do not form such a run. The step numbers next to the lines give the
    direction (1 = bottom step); without them the flight's direction is not settled.

    Offices often draw each step as a twin line: the tread's nosing and, a few cm up the flight, the riser. Two runs
    of the same count and going, offset by at most STAIR_NOSING_PER_GOING of the going, are one flight; its risers
    are the upper line of each twin, so the twin is settled only together with the direction.

    A flight is open floor between its risers: a run whose rectangle wholly holds a closed polygon (a window, a
    column, a wall) is not a flight (R1e). Without this, the inner faces of a U plan's side walls, one per sheet
    10.6 m apart and 18.5 m long, made an 8-riser "flight" and lost their walls; structural grid lines made a
    52 x 20 m one. No size gate relative to the going: on such a false run the "going" is metres long.
    Returns (runs, the segments that are not risers)."""
    L = []
    for i, (a, b, _) in enumerate(segs):
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy)
        if n > 0:
            L.append((i, a, b, n, math.degrees(math.atan2(dy, dx)) % 180.0))
    used: set[int] = set()
    lanes: list[list[tuple[float, int, tuple[float, float], tuple[float, float]]]] = []
    for i, a, b, n, g in sorted(L, key=lambda t: -t[3]):
        if i in used:
            continue
        tx, ty = (b[0] - a[0]) / n, (b[1] - a[1]) / n
        grp = []
        for j, a2, b2, n2, g2 in L:
            d = abs(g - g2); d = min(d, 180.0 - d)
            if j in used or d > LINE_PARALLEL_DEG or abs(n2 - n) > STAIR_REL_TOL * n:
                continue
            s0 = sorted(((a2[0] - a[0]) * tx + (a2[1] - a[1]) * ty, (b2[0] - a[0]) * tx + (b2[1] - a[1]) * ty))[0]
            if abs(s0) > STAIR_REL_TOL * n:
                continue
            m = ((a2[0] + b2[0]) / 2 - a[0]) * -ty + ((a2[1] + b2[1]) / 2 - a[1]) * tx
            if (b2[0] - a2[0]) * tx + (b2[1] - a2[1]) * ty < 0:
                # every riser of a lane runs the same way: a drafter draws some lines backwards, and the well
                # [a0, b0, b1, a1] of a first and last riser drawn opposite ways is a zero-area bowtie (G4: it
                # crashed section generation)
                a2, b2 = b2, a2
            grp.append((m, j, a2, b2))
        grp.sort()
        # the longest chain of equal steps that contains line i; lines in between (the other line of a twin, a grid
        # line) are stepped over, not allowed to split the flight
        k = next(q for q, t in enumerate(grp) if t[1] == i)
        best: list = [grp[k]]
        for lo in range(max(0, k - 2), k + 1):
            for hi in (lo + 1, lo + 2):
                if hi >= len(grp):
                    continue
                step = grp[hi][0] - grp[lo][0]
                if not (STAIR_GOING_PER_WIDTH[0] * n <= step <= STAIR_GOING_PER_WIDTH[1] * n):
                    continue
                chain = [grp[lo], grp[hi]]
                for t in grp[hi + 1:]:
                    if abs(t[0] - chain[-1][0] - step) <= STAIR_REL_TOL * step:
                        chain.append(t)
                    elif t[0] - chain[-1][0] > step * (1 + STAIR_REL_TOL):
                        break
                for t in reversed(grp[:lo]):
                    if abs(chain[0][0] - t[0] - step) <= STAIR_REL_TOL * step:
                        chain.insert(0, t)
                    elif chain[0][0] - t[0] > step * (1 + STAIR_REL_TOL):
                        break
                if any(t[1] == i for t in chain) and len(chain) > len(best):
                    best = chain
        if len(best) < STAIR_MIN_RISERS:
            continue
        if _holds_a_polygon(best, polys):
            continue
        used.update(t[1] for t in best)
        lanes.append(best)

    def mid(t):
        return ((t[2][0] + t[3][0]) / 2, (t[2][1] + t[3][1]) / 2)

    def twin_offset(A, B) -> float | None:
        """Offset of lane B from lane A along A's order, if B is A's nosing/riser twin."""
        if len(A) != len(B):
            return None
        (ax, ay), (bx, by) = mid(A[0]), mid(A[1])
        step = math.hypot(bx - ax, by - ay)
        ux, uy = (bx - ax) / step, (by - ay) / step
        offs = []
        for p, q in zip(A, B):
            (px, py), (qx, qy) = mid(p), mid(q)
            along, across = (qx - px) * ux + (qy - py) * uy, (qx - px) * -uy + (qy - py) * ux
            if abs(across) > STAIR_REL_TOL * step:
                return None
            offs.append(along)
        if not (0 < abs(offs[0]) <= STAIR_NOSING_PER_GOING * step):
            return None
        return offs[0] if all(abs(o - offs[0]) <= STAIR_REL_TOL * step for o in offs) else None

    runs: list[_StairRun] = []
    taken: set[int] = set()
    for x, A in enumerate(lanes):
        if x in taken:
            continue
        twin = next(((y, o) for y, B in enumerate(lanes) if y != x and y not in taken
                     and (o := twin_offset(A, B)) is not None), None)
        lines = [(t[2], t[3]) for t in A]
        up = _step_order(lines, texts)
        if twin is not None:
            y, off = twin
            taken.add(y)
            other = [(t[2], t[3]) for t in lanes[y]]
            if up is not None:
                # the riser is the twin's upper line: B lies up the flight when its offset runs the way the flight rises
                lines = other if (off > 0) == up else lines
        run = _StairRun(lines, up)
        if up is not None:
            run.goes_on = _goes_on(lines if up else lines[::-1], texts)
        runs.append(run)
    return runs, [sg for i, sg in enumerate(segs) if i not in used]


def _holds_a_polygon(lane, polys: Sequence[_Poly]) -> bool:
    """True if the rectangle spanned by the lane's first and last lines wholly holds a closed polygon. Shrunk by
    STAIR_REL_TOL of the going so that a polygon touching the outer risers or the risers' ends (a stringer, a landing)
    does not count."""
    if not polys:
        return False
    (_, _, a0, b0), (_, _, a1, b1) = lane[0], lane[-1]
    step = abs(lane[-1][0] - lane[0][0]) / (len(lane) - 1)
    rect = Polygon([a0, b0, b1, a1]).convex_hull.buffer(-STAIR_REL_TOL * step)
    if rect.is_empty:
        return False
    return any(rect.contains(p.geom) for p in polys)


def _goes_on(lines, texts: list[_Text]) -> bool:
    """A step number one past the run's last (N+1) near the run: the stair continues (winders, a landing and a second
    flight) and the run is only part of it; its riser count would not divide the storey height."""
    n = len(lines)
    a, b = lines[-1]
    cx, cy, w = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, math.dist(a, b)
    for t in texts:
        m = _STEP_NO.match(t.text)
        if m and int(m.group(1)) == n + 1 and math.hypot(t.x - cx, t.y - cy) <= STAIR_GOES_ON_PER_WIDTH * w:
            return True
    return False


def _step_order(lines, texts: list[_Text]) -> bool | None:
    """Step numbers stand on the tread above their riser: number j+1 on the tread between riser j and riser j+1 (the
    last one on the strip past the last riser), anywhere along it (offices write it at one end or on the walking
    line). The order of the lines in which numbers 1..N read that way is bottom -> top: True if it is the order
    given, False if reversed, None if neither (numbers missing or out of order: not settled)."""
    nums = [(t, int(m.group(1))) for t in texts if (m := _STEP_NO.match(t.text)) and not t.stair]

    def read(ls) -> list[_Text] | None:
        (a0, b0), (a1, _) = ls[0], ls[1]
        w = math.dist(a0, b0)
        tx, ty = (b0[0] - a0[0]) / w, (b0[1] - a0[1]) / w
        nx, ny = -ty, tx
        if ((a1[0] - a0[0]) * nx + (a1[1] - a0[1]) * ny) < 0:
            nx, ny = -nx, -ny                                      # the normal points along this order
        u = [((a[0] - a0[0]) * nx + (a[1] - a0[1]) * ny) for a, _ in ls]
        step = (u[-1] - u[0]) / (len(u) - 1)
        got: list[_Text] = []
        for j in range(len(ls)):
            lo, hi = u[j], (u[j + 1] if j + 1 < len(u) else u[j] + step)
            on = [(t, k) for t, k in nums
                  if lo < (t.x - a0[0]) * nx + (t.y - a0[1]) * ny < hi
                  and -0.1 * w <= (t.x - a0[0]) * tx + (t.y - a0[1]) * ty <= 1.1 * w]
            mine = [t for t, k in on if k == j + 1]
            if not mine or any(k != j + 1 for _, k in on):
                return None
            got.append(mine[0])
        return got

    for order, ls in ((True, lines), (False, lines[::-1])):
        got = read(ls)
        if got is not None:
            for t in got:
                t.stair = True
            return order
    return None


def _collect(doc) -> tuple[list[_Poly], list[_Text], list[_StairRun]]:
    polys, texts = [], []
    segs = []
    for e in doc.modelspace():
        t = e.dxftype()
        if t == "LINE":
            s0, s1 = e.dxf.start, e.dxf.end
            segs.append(((float(s0.x), float(s0.y)), (float(s1.x), float(s1.y)), str(e.dxf.layer)))
            continue
        if t == "LWPOLYLINE" and not e.closed:
            q = [(float(p[0]), float(p[1])) for p in e.get_points("xy")]
            segs += [(a, b, str(e.dxf.layer)) for a, b in zip(q[:-1], q[1:])]
            continue
        if t == "LWPOLYLINE" and e.closed:
            pts = [(float(p[0]), float(p[1])) for p in e.get_points("xy")]
        elif t == "POLYLINE" and e.is_closed:
            pts = [(float(v.dxf.location.x), float(v.dxf.location.y)) for v in e.vertices]
        elif t == "TEXT":
            p = e.dxf.insert
            texts.append(_Text(e.dxf.text, float(p.x), float(p.y)))
            continue
        elif t == "MTEXT":
            p = e.dxf.insert
            texts.append(_Text(e.plain_text(), float(p.x), float(p.y)))
            continue
        else:
            continue
        if len(pts) >= 3:
            g = Polygon(pts)
            if g.is_valid and g.area > 0:
                sides, ang = _rect_metrics(g)
                polys.append(_Poly(pts, g, sides=sides, angle=ang, layer=str(e.dxf.layer)))
    runs: list[_StairRun] = []
    if segs:
        runs, segs = _stair_runs(segs, texts, polys)   # before line pairing: risers 280 mm apart would pair into "walls"
    if segs:
        polys += _rects_from_lines(segs)
    return polys, texts, runs


def _infer_unit(elongated: list[_Poly], insunits: int, sorular: list[Soru]) -> float | None:
    """mm per drawing unit, from the median short side of elongated polygons (walls and openings)."""
    if not elongated:
        sorular.append(Soru(nerede="çizim", ne="birim", ayrinti="duvar adayı yok; birim çıkarılamadı"))
        return None
    med = statistics.median(p.sides[0] for p in elongated)
    lo, hi = WALL_THICKNESS_MM
    fits = [mm for mm in (1.0, 10.0, 1000.0) if lo <= med * mm <= hi]
    header = _UNITS_MM.get(insunits)
    if len(fits) == 1:
        if header is not None and header != fits[0]:
            sorular.append(Soru(nerede="çizim", ne="birim",
                                ayrinti=f"$INSUNITS {header:g} mm/birim diyor, duvar kalınlığı {fits[0]:g} mm/birim diyor; "
                                        f"geometri kullanıldı (GEÇİCİ)"))
        return fits[0]
    if header is not None and header in fits:
        return header
    sorular.append(Soru(nerede="çizim", ne="birim",
                        ayrinti=f"duvar kalınlığı medyanı {med:g} birim; birim belirsiz (adaylar {fits})"))
    return None


def _regularize(own: list[_Poly], mm: float) -> int:
    """Snap rectangles of one storey onto shared face lines. Returns the number of polygons changed.

    1. dominant direction = circular mean (mod 90 deg) of wall angles, weighted by length^2;
    2. each quadrilateral within AXIS_SNAP_DEG of those axes is expressed in that frame, and each of its four
       faces is fitted as the mean of the two vertex coordinates on that face;
    3. parallel faces of ALL elements in the storey are clustered (single linkage, gap <= FACE_CLUSTER_MM) and
       replaced by the cluster mean. A wall's outer face and the outer face of the window in it are one line.
    Clean drawings are unchanged (the mean of identical values is the value itself)."""
    walls = [p for p in own if p.kind == "wall"]
    if not walls:
        return 0
    # inverse-variance weights: a wall's angle noise scales with 1/length, so its weight with length^2
    c = sum(math.cos(math.radians(4 * p.angle)) * p.sides[1] ** 2 for p in walls)
    s_ = sum(math.sin(math.radians(4 * p.angle)) * p.sides[1] ** 2 for p in walls)
    th = math.degrees(math.atan2(s_, c)) / 4.0
    ct, st = math.cos(math.radians(th)), math.sin(math.radians(th))
    to_l = lambda x, y: (x * ct + y * st, -x * st + y * ct)
    to_w = lambda u, v: (u * ct - v * st, u * st + v * ct)
    rects = []
    for p in own:
        if len(p.pts) != 4:
            continue
        d = (p.angle - th) % 90.0
        if min(d, 90.0 - d) > AXIS_SNAP_DEG:
            continue
        L = [to_l(x, y) for x, y in p.pts]
        us, vs = sorted(q[0] for q in L), sorted(q[1] for q in L)
        faces = {"u0": (us[0] + us[1]) / 2, "u1": (us[2] + us[3]) / 2, "v0": (vs[0] + vs[1]) / 2, "v1": (vs[2] + vs[3]) / 2}
        rects.append((p, faces))
    tol = FACE_CLUSTER_MM / mm
    for axis in ("u", "v"):
        vals = sorted((f[k], i, k) for i, (_, f) in enumerate(rects) for k in (axis + "0", axis + "1"))
        groups: list[list] = []
        cur: list = []
        for v, i, k in vals:
            if cur and v - cur[-1][0] > tol:
                groups.append(cur); cur = []
            cur.append((v, i, k))
        if cur:
            groups.append(cur)
        for g in groups:
            m = sum(v for v, _, _ in g) / len(g)
            for _, i, k in g:
                rects[i][1][k] = m
    changed = 0
    for p, f in rects:
        new = [to_w(f["u0"], f["v0"]), to_w(f["u1"], f["v0"]), to_w(f["u1"], f["v1"]), to_w(f["u0"], f["v1"])]
        if max(math.hypot(a[0] - b[0], a[1] - b[1]) for a, b in zip(new, _match_order(p.pts, new))) > 1e-9:
            changed += 1
        p.pts = new
        p.geom = Polygon(new)
        p.sides, p.angle = _rect_metrics(p.geom)
    return changed


def _match_order(old, new):
    """Old vertices reordered to their nearest new vertex (only to decide whether a polygon moved)."""
    return [min(old, key=lambda q: math.hypot(q[0] - n[0], q[1] - n[1])) for n in new]


def _merge_broken_walls(polys: list[_Poly], texts: list[_Text], mm: float) -> int:
    """Walls cut at openings (issue R2): rebuild one wall body per chain and add the door gaps as openings.

    Elongated polygons on one axis with the same two faces (within FACE_CLUSTER_MM) are chained along the axis when
    they touch or leave a gap. A chain is accepted only if it alternates wall / opening / wall ... and EVERY opening
    (a glazing rectangle in the gap, or an empty door gap) agrees with the written width of a nearby tag within
    TAG_WIDTH_AGREE_MM. Two independent channels, geometry and text, must agree; otherwise nothing is merged.
    Returns the number of chains merged. Mutates `polys`."""
    tags = [(Point(t.x, t.y), g[1] * 10.0) for t in texts if (g := _tag(t.text))]
    tol = FACE_CLUSTER_MM / mm
    # squares are excluded: a square column on the same face lines as a wall of its thickness is not a wall piece
    # (benchmark none, cases 210/220: 300 mm walls with 300x300 columns lost a column to the chain)
    el = [p for p in polys if not p.kind and len(p.pts) == 4 and p.sides[0] > 0
          and p.sides[1] / p.sides[0] >= COLUMN_SQUARE_ASPECT]
    groups: list[tuple[tuple[float, float], list]] = []
    if not el:
        return 0
    # grouping frame: the drawing's dominant axis (length^2-weighted, mod 90 deg) — NOT the first piece's own noisy
    # angle, which tilts the test for a long piece by mm (benchmark messy: opening_type failures at dev seed)
    c4 = sum(math.cos(math.radians(4 * p.angle)) * p.sides[1] ** 2 for p in el)
    s4 = sum(math.sin(math.radians(4 * p.angle)) * p.sides[1] ** 2 for p in el)
    base = math.degrees(math.atan2(s4, c4)) / 4.0
    for p in el:
        d = (p.angle - base) % 180.0
        if min(abs(d), abs(d - 90.0), abs(d - 180.0)) > AXIS_SNAP_DEG:
            continue
        a_ = math.radians(base if min(abs(d), abs(d - 180.0)) <= AXIS_SNAP_DEG else base + 90.0)
        gx, gy = math.cos(a_), math.sin(a_)
        us = sorted(x * gx + y * gy for x, y in p.pts)
        vs = sorted(-x * gy + y * gx for x, y in p.pts)
        item = (p, ((us[0] + us[1]) / 2, (us[2] + us[3]) / 2), (vs[0] + vs[1]) / 2, (vs[2] + vs[3]) / 2)
        for (hx, hy), items in groups:
            if abs(hx - gx) < 1e-9 and abs(hy - gy) < 1e-9 and                     any(abs(item[2] - it[2]) <= tol and abs(item[3] - it[3]) <= tol for it in items):
                items.append(item)
                break
        else:
            groups.append(((gx, gy), [item]))
    merged = 0
    for g_i, ((gx, gy), items) in enumerate(groups):
        # the axis of a chain from ALL its pieces (length^2-weighted, mod 180 deg), and each piece's faces as the
        # mean of the two vertices on that face. Taking the first piece's angle and extreme vertices let a short
        # noisy stub tilt a 10 m chain by mm (benchmark broken_walls+jitter_0.1: 12/30 at dev seed).
        c2 = sum(math.cos(math.radians(2 * it[0].angle)) * it[0].sides[1] ** 2 for it in items)
        s2 = sum(math.sin(math.radians(2 * it[0].angle)) * it[0].sides[1] ** 2 for it in items)
        th = math.atan2(s2, c2) / 2.0
        gx, gy = math.cos(th), math.sin(th)
        new_items = []
        for it in items:
            us = sorted(x * gx + y * gy for x, y in it[0].pts)
            vs = sorted(-x * gy + y * gx for x, y in it[0].pts)
            new_items.append((it[0], ((us[0] + us[1]) / 2, (us[2] + us[3]) / 2), (vs[0] + vs[1]) / 2, (vs[2] + vs[3]) / 2))
        items = new_items
        groups[g_i] = ((gx, gy), items)
        items.sort(key=lambda it: it[1][0])
        i = 0
        while i < len(items):
            chain: list[tuple[str, Any]] = [("item", items[i])]
            j = i
            while j + 1 < len(items):
                gap = items[j + 1][1][0] - items[j][1][1]
                if abs(gap) <= tol:
                    chain.append(("item", items[j + 1]))
                elif tol < gap * mm <= 3000.0:
                    chain.append(("gap", (items[j][1][1], items[j + 1][1][0])))
                    chain.append(("item", items[j + 1]))
                else:
                    break
                j += 1
            # the chain ends at its first position that is not wall / tag-confirmed opening / wall ...: a gap without
            # a matching tag is a BREAK between two walls, not a reason to reject the confirmed part before it
            # (benchmark broken_walls case 265: a U plan's 3000 mm courtyard gap on the same face lines as two walls
            # made the whole chain fail, so a wall cut by a confirmed window was left in three pieces)
            good = 0
            for k, (kind, it) in enumerate(chain):
                if k % 2 == 0 and kind != "item":
                    break
                if k % 2 == 1:
                    a, b = (it[1] if kind == "item" else it)
                    v0 = chain[k - 1][1][2]; v1 = chain[k - 1][1][3]
                    cu, cv = (a + b) / 2, (v0 + v1) / 2
                    cx, cy = cu * gx - cv * gy, cu * gy + cv * gx
                    width_mm = (b - a) * mm
                    near = [w for pt, w in tags if pt.distance(Point(cx, cy)) * mm <= TAG_MAX_DIST_MM]
                    if not any(abs(w - width_mm) <= TAG_WIDTH_AGREE_MM for w in near):
                        break
                good = k + 1
            chain = chain[:good - (good % 2 == 0)] if good else []   # end on a wall piece
            ok = len(chain) >= 3
            j = i + sum(1 for kind, _ in chain if kind == "item") - 1
            if ok:
                first, last = chain[0][1], chain[-1][1]
                u0, u1, v0, v1 = first[1][0], last[1][1], first[2], first[3]
                to_w = lambda u, v, gx=gx, gy=gy: (u * gx - v * gy, u * gy + v * gx)
                body = [to_w(u0, v0), to_w(u1, v0), to_w(u1, v1), to_w(u0, v1)]
                for k, (kind, it) in enumerate(chain):
                    if k % 2 == 0:
                        polys.remove(it[0])
                    elif kind == "gap":
                        a, b = it
                        door = [to_w(a, v0), to_w(b, v0), to_w(b, v1), to_w(a, v1)]
                        g = Polygon(door); sd, an = _rect_metrics(g)
                        polys.append(_Poly(door, g, sides=sd, angle=an, layer="(gap)"))
                g = Polygon(body); sd, an = _rect_metrics(g)
                polys.append(_Poly(body, g, sides=sd, angle=an, layer="(merged)"))
                merged += 1
                i = j + 1
            else:
                i += 1
    return merged


def _floor_no(title: str) -> int | None:
    t = title.upper()
    if "ZEMİN" in t or "ZEMIN" in t:
        return 0
    if "BODRUM" in t:
        return -1
    m = re.search(r"(\d+)\s*\.?\s*KAT", t)
    return int(m.group(1)) if m else None


def _quad_lines(p: _Poly) -> list[list[float]]:
    """The two long, parallel faces of a wall as drawing-unit line segments."""
    pts = p.pts
    edges = [(pts[i], pts[(i + 1) % len(pts)]) for i in range(len(pts))]
    edges.sort(key=lambda e: -math.hypot(e[1][0] - e[0][0], e[1][1] - e[0][1]))
    return [[a[0], a[1], b[0], b[1]] for a, b in edges[:2]]


def _classify_by_name(polys: list[_Poly]) -> None:
    for p in polys:
        up = p.layer.upper()
        for kind, prefixes in NAME_BASELINE.items():
            if any(up.startswith(x) for x in prefixes):
                p.kind = kind
                break


def oku(yol: str | Path, denizlik_m: float | None = None, siniflama: str = "geometri") -> ReadResult:
    """Read a draft plan. `denizlik_m`: DECLARED window sill height (architect decision, e.g. from proje.yaml).
    Without it, sills are not invented: windows sit at floor level, marked GEÇİCİ, with one question each.
    `siniflama`: "geometri" (the product) or "katman" (name-based baseline, used only to measure the difference)."""
    doc = ezdxf.readfile(str(yol))
    sorular: list[Soru] = []
    polys, texts, runs = _collect(doc)
    return _oku_siniflanmis(doc, polys, texts, sorular, denizlik_m, by_name=siniflama == "katman", runs=runs)


def _oku_siniflanmis(doc, polys, texts, sorular, denizlik_m, by_name: bool, runs=()) -> ReadResult:
    yol = getattr(doc, "filename", None) or "plan"
    if by_name:
        _classify_by_name(polys)
        frames = [p for p in polys if p.kind == "frame"]
        elongated = [p for p in polys if p.kind in ("wall", "opening")]
        mm = _infer_unit(elongated, int(doc.header.get("$INSUNITS", 0)), sorular)
        if mm is None:
            return ReadResult({"birim_metre": None, "kat": [], "pafta": []}, sorular)
        rest = [p for p in polys if p.kind != "frame"]
        unknown = [p for p in rest if not p.kind]
        return _assemble(yol, polys, texts, frames, unknown, mm, sorular, denizlik_m, runs)

    # 0) line pairs whose separation is not a wall thickness (two grid lines 4 m apart) are not walls. Done before
    #    frame detection, which they would otherwise fool, with a provisional unit (median of elongated polygons;
    #    the real inference below raises any question).
    if any(p.from_lines for p in polys):
        mm0 = _infer_unit([p for p in polys if p.sides[0] > 0 and p.sides[1] / p.sides[0] >= WALL_MIN_ASPECT],
                          int(doc.header.get("$INSUNITS", 0)), [])
        if mm0 is not None:
            lo_t, hi_t = LINE_PAIR_THICKNESS_MM
            # the SEPARATION is the thickness, not the rectangle's short side: the two 15 cm end lines of the walls
            # either side of a T junction are 4.2 m apart and made a 15 x 420 cm "wall" closing the junction
            # (R1d, found by the audit benchmark). A wall is two parallel faces whose distance is a wall thickness.
            keep = [p for p in polys if not p.from_lines or lo_t <= p.sep * mm0 <= hi_t]
            polys[:] = keep

    # 1) frames: polygons that fully contain >= 3 polygons, among them elongated ones running in at least two
    #    directions. (A wall also contains polygons — its openings — but those are all parallel to it.)
    for p in polys:
        inner = [q for q in polys if q is not p and p.geom.contains(q.geom)]
        dirs = {round(q.angle / 15.0) % 12 for q in inner
                if q.sides[0] > 0 and q.sides[1] / q.sides[0] >= WALL_MIN_ASPECT}
        if len(inner) >= 3 and len(dirs) >= 2:
            p.kind = "frame"
    frames = [p for p in polys if p.kind == "frame"]
    # nested frames: keep the innermost (a frame that contains another frame is a sheet border)
    frames = [f for f in frames if not any(g is not f and f.geom.contains(g.geom.centroid) for g in frames)]
    for p in polys:
        if p.kind == "frame" and p not in frames:
            p.kind = "border"

    rest = [p for p in polys if not p.kind]
    elongated = [p for p in rest if p.sides[0] > 0 and p.sides[1] / p.sides[0] >= WALL_MIN_ASPECT]
    mm = _infer_unit(elongated, int(doc.header.get("$INSUNITS", 0)), sorular)
    if mm is None:
        return ReadResult({"birim_metre": None, "kat": [], "pafta": []}, sorular)

    # 1b) walls cut at openings (R2): merge chains that geometry AND tags agree on, then re-collect
    n_merged = _merge_broken_walls(polys, texts, mm)
    if n_merged:
        rest = [p for p in polys if not p.kind]
        elongated = [p for p in rest if p.sides[0] > 0 and p.sides[1] / p.sides[0] >= WALL_MIN_ASPECT]

    # 2) walls vs openings: an elongated polygon inside another elongated polygon is an opening
    for p in elongated:
        host = [q for q in elongated if q is not p and q.geom.area > p.geom.area
                and q.geom.buffer(_EPS).intersection(p.geom).area >= OPENING_INSIDE_RATIO * p.geom.area]
        p.kind = "opening" if host else "wall"
    # 3) compact rectangles (aspect < WALL_MIN_ASPECT, column sized): a wall stub or a column?
    #    Square -> column. Otherwise the short side decides: as thick as the drawing's walls (within
    #    STUB_THICKNESS_AGREE_MM) -> wall stub; otherwise -> column (e.g. a 30x60 column between 20 cm walls).
    #    Before this, rectangles of aspect 2.0-2.5 fell through as unclassified and 20x32 wall stubs became columns.
    wall_t = sorted({round(q.sides[0] * mm) for q in polys if q.kind == "wall"})
    for p in rest:
        if p.kind or p.sides[0] <= 0 or p.sides[1] * mm > COLUMN_MAX_SIDE_MM:
            continue
        a = p.sides[1] / p.sides[0]
        if a >= WALL_MIN_ASPECT:
            continue
        if a < COLUMN_SQUARE_ASPECT:
            p.kind = "column"
        elif any(abs(p.sides[0] * mm - t) <= STUB_THICKNESS_AGREE_MM for t in wall_t):
            p.kind = "wall"
        else:
            p.kind = "column"
    unknown = [p for p in rest if not p.kind]
    return _assemble(yol, polys, texts, frames, unknown, mm, sorular, denizlik_m, runs)


def _assemble(yol, polys, texts, frames, unknown, mm, sorular, denizlik_m, runs=()) -> ReadResult:
    if not frames:
        sorular.append(Soru(nerede="çizim", ne="pafta", ayrinti="kat planı çerçevesi bulunamadı; tüm çizim tek kat sayıldı"))
        allg = unary_union([p.geom for p in polys]).envelope
        frames = [_Poly(list(allg.exterior.coords)[:-1], allg, kind="frame")]

    katlar: list[dict[str, Any]] = []
    paftalar: list[dict[str, Any]] = []
    used_nos: set[int] = set()
    n_regularized = 0
    for fi, fr in enumerate(sorted(frames, key=lambda f: f.geom.bounds[0])):
        own = [p for p in polys if p.kind in ("wall", "opening", "column") and fr.geom.contains(p.geom.centroid)]
        n_regularized += _regularize(own, mm)
        ftexts = [t for t in texts if fr.geom.contains(Point(t.x, t.y))]
        walls = [p for p in own if p.kind == "wall"]
        if not walls:
            sorular.append(Soru(nerede=f"pafta {fi}", ne="duvar", ayrinti="çerçevede duvar yok; pafta atlandı"))
            continue
        titles = [t for t in ftexts if _TITLE.search(t.text)]
        title = max(titles, key=lambda t: t.y).text if titles else None
        no = _floor_no(title) if title else None
        if no is None or no in used_nos:
            sorular.append(Soru(nerede=title or f"pafta {fi}", ne="kat numarası",
                                ayrinti="başlıktan kat numarası okunamadı ya da tekrar ediyor"))
            no = None
        else:
            used_nos.add(no)
        kid = f"K{fi}"
        wall_union = unary_union([w.geom for w in walls])
        bx0, by0, bx1, by1 = wall_union.bounds

        duvar = [{"kimlik": f"{kid}.G{j:03d}", "kalinlik_cm": w.sides[0], "govde_cm": w.sides[0],
                  "katman_cm": [w.sides[0]], "aci": w.angle, "cizgiler": _quad_lines(w), "kaynak": "cizili"}
                 for j, w in enumerate(walls)]
        kolon = [{"kimlik": f"{kid}.KL{j:02d}", "merkez": [c.geom.centroid.x, c.geom.centroid.y],
                  "kisa_cm": c.sides[0], "uzun_cm": c.sides[1], "aci": c.angle, "kaynak": "cizili"}
                 for j, c in enumerate(p for p in own if p.kind == "column")]

        # openings + nearest unused tag (greedy by distance; unmatched -> no height -> question in adaptor)
        openings = [p for p in own if p.kind == "opening"]
        tags = [(t, g) for t in ftexts if (g := _tag(t.text))]
        pairs = sorted(((Point(t.x, t.y).distance(o.geom.centroid) * mm, oi, ti)
                        for oi, o in enumerate(openings) for ti, (t, _) in enumerate(tags)), key=lambda x: x[0])
        o_tag: dict[int, int] = {}
        taken: set[int] = set()
        for d, oi, ti in pairs:
            if d > TAG_MAX_DIST_MM or oi in o_tag or ti in taken:
                continue
            o_tag[oi] = ti
            taken.add(ti)
        bosluk = []
        for oi, o in enumerate(openings):
            r = math.radians(o.angle)
            b = {"kimlik": f"{kid}.BS{oi:03d}", "genislik_cm": o.sides[1],
                 "orta": [o.geom.centroid.x, o.geom.centroid.y], "aci": o.angle, "yon": [math.cos(r), math.sin(r)],
                 "tur": {"deger": "dograma"}, "yukseklik_cm": {"deger": None}, "denizlik_cm": {"deger": None},
                 "dograma_cinsi": {"deger": None}}
            if oi in o_tag:
                _, (typ, w_cm, h_cm) = tags[o_tag[oi]]
                # F: the drafts use it for glazed openings without saying door or window -> asked, not guessed
                cins = {"K": "kapi", "P": "pencere"}.get(typ)
                h_mm, w_mm = h_cm * 10.0, w_cm * 10.0
                b["yukseklik_cm"] = {"deger": h_mm / mm}
                drawn_mm = o.sides[1] * mm
                if abs(drawn_mm - w_mm) <= TAG_WIDTH_AGREE_MM:   # two channels agree: written value wins
                    b["genislik_cm"] = w_mm / mm
                    b["genislik_kaynak"] = "etiket+geometri"
                else:
                    sorular.append(Soru(nerede=f"{kid}:{b['kimlik']}", ne="doğrama genişliği ÇELİŞKİ",
                                        ayrinti=f"etiket {w_mm:.0f} mm, çizim {drawn_mm:.1f} mm; çizim kullanıldı (GEÇİCİ)"))
                b["dograma_cinsi"] = {"deger": cins}
                if cins is None:
                    sorular.append(Soru(nerede=f"{kid}:{b['kimlik']}", ne="doğrama cinsi",
                                        ayrinti=f"{typ} etiketi kapı mı pencere mi söylemiyor; ölçüsüyle açıklık "
                                                "olarak modellendi (GEÇİCİ)"))
                if cins == "pencere" and denizlik_m is not None:
                    b["denizlik_cm"] = {"deger": denizlik_m * 1000.0 / mm, "kaynak": "beyan"}
                elif cins == "pencere":
                    sorular.append(Soru(nerede=f"{kid}:{b['kimlik']}", ne="denizlik",
                                        ayrinti="pencere denizlik yüksekliği planda yazılı değil; zemin kotunda modellendi (GEÇİCİ)"))
            bosluk.append(b)

        # rooms: holes of the load-bearing body (walls + columns — a corner column closes the corner between two
        # wall bodies), after a small morphological closing (half the median wall thickness) for drawing gaps.
        # Door-sized gaps do not close. Mitre joins keep rectilinear corners exact.
        # Names come from texts inside the hole; area labels are ignored.
        r_close = statistics.median(w.sides[0] for w in walls) / 2.0
        body = unary_union([wall_union] + [p.geom for p in own if p.kind == "column"])
        closed = body.buffer(r_close, join_style=2).buffer(-r_close, join_style=2)
        bolge = []
        polys_in = list(closed.geoms) if hasattr(closed, "geoms") else [closed]
        holes = [Polygon(h) for g in polys_in for h in g.interiors]
        for j, h in enumerate(holes):
            names = [t.text.strip() for t in ftexts
                     if h.contains(Point(t.x, t.y)) and not t.stair and not _AREA.match(t.text) and not _TAG.match(t.text)
                     and not _TITLE.search(t.text) and t.text.strip()]
            ad = {"deger": names[0], "kaynak": "metin"} if len(names) == 1 else {"deger": None, "kaynak": "yer_tutucu"}
            if len(names) > 1:
                sorular.append(Soru(nerede=f"{kid}.B{j:02d}", ne="mahal sınırı",
                                    ayrinti=f"tek kapalı bölgede {len(names)} mahal adı ({', '.join(names)}); "
                                            f"ayırıcı duvar çizilmemiş — bölünmedi"))
            bolge.append({"kimlik": f"{kid}.B{j:02d}", "sinir": [list(c) for c in h.exterior.coords][:-1],
                          "delikler": None, "ad": ad})

        # stairs (G1): the well is the rectangle of the riser lines; the flight's order comes from the step numbers
        merdiven = []
        for j, run in enumerate(r for r in runs if fr.geom.contains(Point(*r.lines[0][0]))):
            (a0, b0), (a1, b1) = run.lines[0], run.lines[-1]
            kv = {"kimlik": f"{kid}.MR{j:02d}", "sinir": [list(a0), list(b0), list(b1), list(a1)], "rihtlar": None}
            if run.up is None:
                sorular.append(Soru(nerede=f"{kid}:{kv['kimlik']}", ne="merdiven yönü",
                                    ayrinti=f"{len(run.lines)} rıht çizgisi okundu, basamak numaraları sırayı vermiyor; "
                                            "yalnız merdiven kovası modellendi"))
            elif run.goes_on:
                sorular.append(Soru(nerede=f"{kid}:{kv['kimlik']}", ne="merdiven devamı",
                                    ayrinti=f"{len(run.lines)} rıhtlık düz kolun ardından {len(run.lines) + 1} numaralı "
                                            "basamak var (dönen basamak ya da sahanlık); merdivenin tamamı okunamadı, "
                                            "yalnız kova modellendi"))
            else:
                ls = run.lines if run.up else run.lines[::-1]
                kv["rihtlar"] = [[list(a), list(b)] for a, b in ls]
            merdiven.append(kv)

        katlar.append({"kat_no": no, "kimlik_on": kid, "pafta_adi": title, "kot_m": {"deger": None},
                       "yukseklik_m": {"deger": None}, "oteleme": {"deger": None, "_bbox": (bx0, by0, bx1, by1)},
                       "duvar_govde": duvar, "kolon": kolon, "bosluk": bosluk, "bolge": bolge, "merdiven_kova": merdiven})
        x0, y0, x1, y1 = fr.geom.bounds
        paftalar.append({"ad": {"deger": title}, "kat_no": {"deger": no}, "kutu": [x0, y0, x1, y1]})

    # storey alignment (issue R4): column anchors first — columns continue between storeys, so the translation that
    # stacks >= 3 columns within 1 mm is the alignment (source: column trace, no question). Without it, fall back to
    # the centre of the wall envelope, which is an ASSUMPTION -> a question for that storey.
    if katlar:
        ref = min(katlar, key=lambda k: (k["kat_no"] is None, k["kat_no"] or 0))
        rx0, ry0, rx1, ry1 = ref["oteleme"]["_bbox"]
        rcx, rcy = (rx0 + rx1) / 2, (ry0 + ry1) / 2
        ref_cols = [tuple(c["merkez"]) for c in ref["kolon"]]
        for k in katlar:
            x0, y0, x1, y1 = k["oteleme"].pop("_bbox")
            if k is ref:
                k["oteleme"]["deger"] = [-rx0, -ry0]
                continue
            anchor = kolon_capasi(ref_cols, [tuple(c["merkez"]) for c in k["kolon"]], tol=1.0 / mm)
            if anchor is not None:
                (tx, ty), n = anchor
                k["oteleme"]["deger"] = [tx - rx0, ty - ry0]
                k["oteleme"]["kaynak"] = f"kolon izi ({n} kolon)"
                continue
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            k["oteleme"]["deger"] = [-rx0 - (cx - rcx), -ry0 - (cy - rcy)]
            sorular.append(Soru(nerede=k["pafta_adi"] or k["kimlik_on"], ne="kat hizalaması",
                                ayrinti="kolon çapası bulunamadı (< 3 kolon 1 mm içinde üst üste gelmiyor); katlar duvar "
                                        "zarfının merkezinden hizalandı (GEÇİCİ)"))

    rapor = {"cokgen": len(polys), "cerceve": len(frames), "duvar": sum(p.kind == "wall" for p in polys),
             "bosluk": sum(p.kind == "opening" for p in polys), "kolon": sum(p.kind == "column" for p in polys),
             "siniflanamayan": len(unknown), "mm_birim": mm, "duzeltilen_cokgen": n_regularized}
    if unknown:
        sorular.append(Soru(nerede="çizim", ne="sınıflanamayan geometri",
                            ayrinti=f"{len(unknown)} kapalı çokgen duvar/boşluk/kolon/çerçeve sınıfına girmedi (elenmedi, raporlandı)"))
    return ReadResult({"birim_metre": 1000.0 / mm, "kat": katlar, "pafta": paftalar,
                       "kaynak_dosya_adi": Path(yol).stem}, sorular, rapor)
