"""Independent audit channel: a generated SECTION is checked against the raw DRAFT PLAN, at 1 mm.

Why: a pipeline that checks its output against its own model only proves that it agrees with itself.
This audit therefore reads two *files*, never the model and never the reader:

  plan channel     raw closed polygons of the draft DXF crossed by the section line
                   (no classification: walls, columns and openings inside walls simply merge into solid
                   intervals along the line)
  section channel  cut solids drawn in the section DXF (cut wall / cut column layers of the style catalog),
                   per storey band

Both are reduced to solid intervals along the cut line and compared offset-invariantly (the section's
horizontal origin is a drawing convention, so relative positions and lengths are compared). Every plan
interval must have a section interval with both ends within the tolerance, and vice versa.

Stairs (G1), same files, same offset:
  plan channel     loose LINEs of the raw plan crossed by the cut line that form a flight by the audit's own rule
                   (>= 3 crossings of equal-length lines at an equal going of 150-400 mm); the bottom end is the one
                   next to the TEXT "1" (the drafter's step number)
  section channel  vertical edges of open polylines on the stair layer = risers (u, z bottom, z top)
  checks           same riser count per storey; every riser at the plan's position within the tolerance; the risers
                   split the storey band evenly and run from its floor to the floor above; the bottom riser is at
                   the plan's step 1 end (a flight drawn the wrong way round fails)
  nosing twins     a second crossing within STAIR_NOSING_FRAC of the going next to every riser line is the tread's
                   nosing; the riser is the twin's upper line (taken from the step-1 end), the audit's own rule
  SHARED CONVENTIONS (not independent of the pipeline): one riser line per riser, the last line at the floor
                   above, so riser height = storey band / line count; and of a twin line the upper one is the riser.
                   A drafting habit that breaks either would make reader and audit wrong the same way and still PASS.
                   Measured on 24 real draft plans of one practice (docs/benchmark/stairs-real-drafts.md): no
                   numbered flight had fewer riser lines than step numbers; steps were drawn as twin lines.

Conventions the audit shares with the pipeline, stated explicitly (they are declarations, not readings):
  * storey heights come from the project declaration;
  * storeys are aligned on column anchors (>= 3 columns stacked within 1 mm), else on the envelope centre.
    The audit finds columns in the raw plan with its OWN rule (compact quadrilaterals of 200-1200 mm, aspect < 2.5);
  * the plan's unit comes from $INSUNITS of the plan file (the reader infers it from geometry instead).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import ezdxf
from ezdxf.entities import LWPolyline
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from bina.geometri.hizalama import kolon_capasi
from dogrula.ham_plan import ELONGATED, read_storeys
from turet.stil import katman

_UNITS_MM = {4: 1.0, 5: 10.0, 6: 1000.0}
SAMPLE_ABOVE_FLOOR_MM = 10.0
STUB_MIN_ASPECT = 1.2     # below this a compact rectangle is a column, never a wall stub (origin convention)
STUB_THICKNESS_MM = 5.0   # a wall stub is as thick as an elongated wall of its storey, within this
MIN_SOLID_MM = 10.0   # narrower solid intervals are drafting slivers (e.g. a door rectangle 0.1 mm off its wall);
                      # the thinnest real body is a partition of ~80 mm
# door/window tag: TYPE(W/H) or TYPE W/H in cm, TYPE K/P/F (shared convention with the reader, audits.md)
_W = r"(\d+(?:[.,]\d+)?)\s*[/xX×]\s*(\d+(?:[.,]\d+)?)"
_TAG = re.compile(r"^\s*([KPF])\s*\d*\s*(?:\(\s*" + _W + r"\s*\)|\s" + _W + r")\s*$", re.I)


@dataclass
class AuditResult:
    ok: bool
    max_dev_mm: float
    bands: list[dict] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def _closed_polys(msp):
    out = []
    for e in msp.query("LWPOLYLINE"):
        if e.closed:
            pts = [(float(x), float(y)) for x, y in e.get_points("xy")]
            if len(pts) >= 3:
                g = Polygon(pts)
                if g.is_valid and g.area > 0:
                    out.append((e.dxf.layer, g))
    return out


def _merge(iv: list[tuple[float, float]], gap: float) -> list[tuple[float, float]]:
    iv = sorted(iv)
    out: list[list[float]] = []
    for a, b in iv:
        if out and a <= out[-1][1] + gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [(a, b) for a, b in out]


def _spans(h) -> bool:
    """An opening runs along its wall: long side >= ELONGATED x depth. A square column as thick as the wall lies wholly
    inside the corner's wall rectangles and was an "opening" (measured, audit bench seed 11, 3 of 30 clean cases)."""
    xs, ys = h.minimum_rotated_rectangle.exterior.xy
    e1 = ((xs[1] - xs[0]) ** 2 + (ys[1] - ys[0]) ** 2) ** 0.5
    e2 = ((xs[2] - xs[1]) ** 2 + (ys[2] - ys[1]) ** 2) ** 0.5
    return min(e1, e2) > 0 and max(e1, e2) >= ELONGATED * min(e1, e2)


_FRAMES_CACHE: dict = {}


def _plan_frames(plan_path: Path):
    """Floor frames of the raw plan: the largest polygons that contain other polygons, left to right.
    -> (unit, frames, content (solids per storey), doors, drawn closed polygons, openings of V7 rules b-d).
    Cached per file state: every audit channel reads the same plan."""
    st = Path(plan_path).stat()
    key = (str(Path(plan_path).resolve()), st.st_mtime_ns, st.st_size)
    if key not in _FRAMES_CACHE:
        if len(_FRAMES_CACHE) > 16:
            _FRAMES_CACHE.clear()
        _FRAMES_CACHE[key] = _plan_frames_read(plan_path)
    return _FRAMES_CACHE[key]


def _plan_frames_read(plan_path: Path):
    doc = ezdxf.readfile(str(plan_path))
    unit = _UNITS_MM.get(int(doc.header.get("$INSUNITS", 0)))
    polys = [g for _, g in _closed_polys(doc.modelspace())]
    # contents of a sheet frame lie well inside it; a window shares the faces of its wall. With `contains`, a long
    # outer wall holding >= 3 windows was a "frame" (4-storey T/U: 16-20 storeys read; measured, audit bench seed 11)
    frames = [g for g in polys if sum(1 for h in polys if h is not g and g.contains_properly(h)) >= 3]
    frames = [f for f in frames if not any(o is not f and f.contains(o) for o in frames)]
    frames.sort(key=lambda f: f.bounds[0])
    drawn = [[h for h in polys if f.contains(h) and h not in frames] for f in frames]
    # doors: a polygon lying inside another polygon whose nearest plan tag reads "K<n> w/h" (door tag).
    # Read here from the raw TEXT, independently of the reader.
    tags = [(Point(e.dxf.insert.x, e.dxf.insert.y), e.dxf.text) for e in doc.modelspace().query("TEXT")
            if _TAG.match(e.dxf.text or "")]
    doors = []
    for polys_f in drawn:
        d = []
        for h in polys_f:
            if _spans(h) and any(o is not h and o.area > h.area and o.intersection(h).area >= 0.95 * h.area for o in polys_f) and tags:
                near = min(tags, key=lambda t: t[0].distance(h.centroid))
                if near[1].strip().upper().startswith("K"):
                    d.append(h)
        doors.append(d)
    # V7: walls drawn as loose lines or cut at openings (dogrula/ham_plan.py, the audit's own reading). Solid faces
    # and door gaps join the storey's content; openings of rules b-d join the doors / the facade openings.
    # On a drawing of closed polygons this adds nothing.
    content: list[list[Polygon]] = []
    extra: list[list[Polygon]] = []
    raw = read_storeys(doc, unit, frames, drawn) if unit is not None else [None] * len(frames)
    for i, st in enumerate(raw):
        if st is None:
            content.append(drawn[i]); extra.append([])
            continue
        content.append(drawn[i] + st.faces + st.gaps)
        ops = [o for o in st.openings if not any(o.poly is d for d in doors[i])]
        doors[i] += [o.poly for o in ops if o.kind == "K"]
        extra.append([o.poly for o in ops])
    return unit, frames, content, doors, drawn, extra


def _storey_lines(plan_path: Path, hat_mm):
    """-> (unit, content per storey, doors per storey, the line in each storey's drawing coordinates, walls per storey).
    The model-to-drawing frame per storey: floor-0 wall-bbox origin, storeys aligned on columns (audit's own rules)."""
    unit, frames, content, doors, _drawn, _extra = _plan_frames(plan_path)
    if unit is None:
        raise ValueError("plan has no $INSUNITS; the audit does not guess units")
    # model origin convention: floor-0 bbox-min of the WALLS. The audit finds walls with its own rule (elongated
    # quadrilaterals, aspect >= 2.5); taking the bbox of ALL polygons was an instrument defect — a corner column
    # of a rotated drawing sticks out of the walls by a few mm, and a section line nearly parallel to a face
    # turns that into hundreds of mm along the line (adapted example, cut A: 243 mm).
    # A compact rectangle that is not square and is as thick as the elongated walls (within 5 mm) is a wall stub
    # too: without it, a 550 x 250 stub on floor 0 (aspect 2.2) left the walls' bbox and moved the origin 4.8 mm
    # on a rotated drawing (audit bench messy case 20: roof plan and right facade 4.9 mm off). The model counts
    # such a stub as a wall; this is the same CONVENTION (stated in docs/benchmark/audits.md), not the reader's code.
    def sides(g):   # of the minimum rotated rectangle (a rectangle drawn with extra vertices on its edges too)
        r = g.minimum_rotated_rectangle
        xs, ys = r.exterior.xy
        e1 = ((xs[1] - xs[0]) ** 2 + (ys[1] - ys[0]) ** 2) ** 0.5
        e2 = ((xs[2] - xs[1]) ** 2 + (ys[2] - ys[1]) ** 2) ** 0.5
        return min(e1, e2), max(e1, e2)

    def elongated(polys):
        sd = [(g, *sides(g)) for g in polys]
        out_e = [g for g, a, b in sd if a > 0 and b / a >= 2.5]
        thick = {a for g, a, b in sd if a > 0 and b / a >= 2.5}
        out_e += [g for g, a, b in sd if a > 0 and STUB_MIN_ASPECT <= b / a < 2.5
                  and g.area >= 0.99 * a * b
                  and any(abs(a - t) * unit <= STUB_THICKNESS_MM for t in thick)]
        return out_e or list(polys)

    envs = [unary_union(elongated(c)).bounds for c in content]
    rx0, ry0, rx1, ry1 = envs[0]
    rc = ((rx0 + rx1) / 2, (ry0 + ry1) / 2)

    def columns(polys):   # the audit's own column rule, independent of the reader
        out_c = []
        for g in polys:
            pts = list(g.exterior.coords)[:-1]
            if len(pts) != 4:
                continue
            r = g.minimum_rotated_rectangle
            xs, ys = r.exterior.xy
            e1 = ((xs[1] - xs[0]) ** 2 + (ys[1] - ys[0]) ** 2) ** 0.5 * unit
            e2 = ((xs[2] - xs[1]) ** 2 + (ys[2] - ys[1]) ** 2) ** 0.5 * unit
            # compact rectangles (aspect < 2.5), not only squares: 30x60 columns are common. A wall stub that
            # passes too is still a valid anchor — anchoring only needs features that stack within 1 mm.
            if 200.0 <= min(e1, e2) and max(e1, e2) <= 1200.0 and max(e1, e2) < 2.5 * min(e1, e2):
                out_c.append((g.centroid.x, g.centroid.y))
        return out_c

    ref_cols = columns(content[0])
    (ax, ay), (bx, by) = hat_mm
    lines, frames_t = [], []
    for (x0, y0, x1, y1), polys in zip(envs, content):
        anchor = kolon_capasi(ref_cols, columns(polys), tol=1.0 / unit) if polys is not content[0] else ((0.0, 0.0), 0)
        if anchor is not None:
            t = anchor[0]
        else:
            t = (rc[0] - (x0 + x1) / 2, rc[1] - (y0 + y1) / 2)
        # model (mm) -> this floor's drawing coordinates: floor-0 bbox-min origin, then floor k = floor 0 - t
        def to_dwg(px, py, t=t):
            return (px / unit + rx0 - t[0], py / unit + ry0 - t[1])
        lines.append(LineString([to_dwg(ax, ay), to_dwg(bx, by)]))
        frames_t.append((rx0 - t[0], ry0 - t[1]))   # drawing = model / unit + this
    return unit, content, doors, lines, [elongated(c) for c in content], frames_t


def plan_intervals(plan_path: Path, hat_mm: tuple[tuple[float, float], tuple[float, float]]) -> list[list[tuple[float, float]]]:
    """Solid intervals (mm along the line) per storey, line given in model coordinates (mm)."""
    unit, content, doors, lines, _, _ = _storey_lines(plan_path, hat_mm)
    out = []
    for line, polys, drs in zip(lines, content, doors):
        iv = []
        solid = unary_union(polys).difference(unary_union(drs)) if drs else unary_union(polys)
        for g in getattr(solid, "geoms", [solid]):
            hit = line.intersection(g)
            for part in getattr(hit, "geoms", [hit]):
                if part.is_empty or part.length == 0:
                    continue
                s = [line.project(Point(q)) for q in part.coords]
                iv.append((min(s) * unit, max(s) * unit))
        out.append([q for q in _merge(iv, gap=0.5) if q[1] - q[0] >= MIN_SOLID_MM])
    return out


def section_intervals(section_path: Path, stil: dict, storey_bands_mm: list[tuple[float, float]]) -> list[list[tuple[float, float]]]:
    """Cut solid intervals (mm along the cut) per storey band, from the section DXF (cm, $INSUNITS 5)."""
    doc = ezdxf.readfile(str(section_path))
    unit = _UNITS_MM.get(int(doc.header.get("$INSUNITS", 0)), 10.0)
    layers = {katman(stil, "kesit", k)[0] for k in ("kesilen_duvar", "kesilen_kolon")}
    solids = []
    for layer, g in _closed_polys(doc.modelspace()):
        if layer not in layers:
            continue
        x0, y0, x1, y1 = (v * unit for v in g.bounds)
        if (x1 - x0) > 2.0 * (y1 - y0):   # slabs (wide, thin) share the wall layer; they are not cut walls
            continue
        solids.append((x0, y0, x1, y1))
    out = []
    for z0, _z1 in storey_bands_mm:
        z = z0 + SAMPLE_ABOVE_FLOOR_MM   # a plan is a horizontal cut just above the floor: beams / door heads are not there
        iv = [(x0, x1) for x0, y0, x1, y1 in solids if y0 <= z <= y1]
        out.append([q for q in _merge(iv, gap=0.5) if q[1] - q[0] >= MIN_SOLID_MM])
    return out


STAIR_GOING_MM = (150.0, 400.0)   # the audit's own flight rule (spacing of riser lines along the cut)
STAIR_MATCH_MM = 2.0              # grouping crossings into one flight (matching only; positions are checked at tol)
STAIR_NOSING_FRAC = 0.25          # a twin crossing within this share of the going is a tread nosing


def plan_risers(plan_path: Path, hat_mm) -> list[tuple[list[float], float | None]]:
    """Per storey: (riser positions in mm along the cut line, position of the bottom riser or None)."""
    unit, _content, _doors, lines, _, _ = _storey_lines(plan_path, hat_mm)
    msp = ezdxf.readfile(str(plan_path)).modelspace()
    segs = [LineString([(e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)]) for e in msp.query("LINE")]
    ones = [Point(e.dxf.insert.x, e.dxf.insert.y) for e in msp.query("TEXT") if (e.dxf.text or "").strip() == "1"]
    out: list[tuple[list[float], float | None]] = []
    for line in lines:
        hits = []
        for sg in segs:
            p = line.intersection(sg)
            if p.geom_type == "Point":
                hits.append((line.project(p) * unit, sg.length * unit, p))
        hits.sort(key=lambda h: h[0])
        best: list = []
        # longest run of equal-length lines at an equal going; other lines crossing in between (a grid line, a door
        # leaf) are skipped, not allowed to split the flight
        for i, h0 in enumerate(hits):
            for h1 in hits[i + 1:]:
                g = h1[0] - h0[0]
                if g > STAIR_GOING_MM[1]:
                    break
                if g < STAIR_GOING_MM[0] or abs(h1[1] - h0[1]) > STAIR_MATCH_MM:
                    continue
                run = [h0, h1]
                for h in hits:
                    if h[0] <= run[-1][0]:
                        continue
                    if h[0] - run[-1][0] > g + STAIR_MATCH_MM:
                        break
                    if abs(h[0] - run[-1][0] - g) <= STAIR_MATCH_MM and abs(h[1] - h0[1]) <= STAIR_MATCH_MM:
                        run.append(h)
                if len(run) >= 3 and len(run) > len(best):
                    best = run
        if not best:
            out.append(([], None))
            continue
        bottom_first = None
        if ones:
            one = min(ones, key=lambda q: min(q.distance(best[0][2]), q.distance(best[-1][2])))
            bottom_first = one.distance(best[0][2]) < one.distance(best[-1][2])
        us = [h[0] for h in best]
        # a twin line a few cm from every riser line (tread nosing + riser, as offices draw a step): the riser is the
        # twin's upper line, so the twin is settled only when the bottom end is known
        g = (us[-1] - us[0]) / (len(us) - 1)
        for d in sorted({round(h[0] - us[0], 1) for h in hits if 0 < abs(h[0] - us[0]) <= STAIR_NOSING_FRAC * g}):
            other = [next((h for h in hits if abs(h[0] - u - d) <= STAIR_MATCH_MM
                           and abs(h[1] - best[0][1]) <= STAIR_MATCH_MM), None) for u in us]
            if all(o is not None for o in other):
                if bottom_first is not None and (d > 0) == bottom_first:
                    us = [o[0] for o in other if o is not None]
                break
        bottom = None if bottom_first is None else (us[0] if bottom_first else us[-1])
        out.append((us, bottom))
    return out


def section_risers(section_path: Path, stil: dict, storey_bands_mm) -> list[list[tuple[float, float, float]]]:
    """Per storey band: risers (u, z bottom, z top) in mm = vertical edges of open polylines on the stair layer."""
    doc = ezdxf.readfile(str(section_path))
    unit = _UNITS_MM.get(int(doc.header.get("$INSUNITS", 0)), 10.0)
    layer = katman(stil, "kesit", "merdiven")[0]
    risers = []
    for e in doc.modelspace().query("LWPOLYLINE"):
        if not isinstance(e, LWPolyline) or e.dxf.layer != layer or e.closed:
            continue
        pts = [(float(x) * unit, float(y) * unit) for x, y in e.get_points("xy")]
        for (u1, z1), (u2, z2) in zip(pts, pts[1:]):
            if abs(u1 - u2) <= 0.01 and abs(z2 - z1) > 0.01:
                risers.append((u1, min(z1, z2), max(z1, z2)))
    return [sorted(r for r in risers if z0 <= (r[1] + r[2]) / 2 <= z1) for z0, z1 in storey_bands_mm]


def _stair_checks(res: AuditResult, plan_path: Path, section_path: Path, hat_mm, storey_bands_mm, stil, shift, tol_mm):
    P = plan_risers(plan_path, hat_mm)
    S = section_risers(section_path, stil, storey_bands_mm)
    for i, ((ps, bottom), ss, (z0, z1)) in enumerate(zip(P, S, storey_bands_mm)):
        band = res.bands[i] if i < len(res.bands) else {}
        band["risers_plan"], band["risers_section"] = len(ps), len(ss)
        if not ps and not ss:
            continue
        if len(ps) != len(ss):
            res.ok = False
            res.problems.append(f"storey {i}: plan has {len(ps)} risers along the cut, section {len(ss)}")
            continue
        dev = 0.0
        su = [u + shift for u, _, _ in ss]
        for a in ps:
            d = min(abs(a - b) for b in su)
            dev = max(dev, d)
            if d > tol_mm:
                res.ok = False
                res.problems.append(f"storey {i}: plan riser at {a:.1f} mm has no section riser within {tol_mm} mm (off by {d:.1f})")
        h = (z1 - z0) / len(ss)
        for u, za, zb in ss:
            d = abs((zb - za) - h)
            dev = max(dev, d)
            if d > tol_mm:
                res.ok = False
                res.problems.append(f"storey {i}: riser at {u + shift:.1f} mm is {zb - za:.1f} mm high, the band splits into {h:.1f}")
        lo = min(ss, key=lambda r: r[1])
        hi = max(ss, key=lambda r: r[2])
        for name, d in (("bottom riser vs floor", abs(lo[1] - z0)), ("top riser vs floor above", abs(hi[2] - z1))):
            dev = max(dev, d)
            if d > tol_mm:
                res.ok = False
                res.problems.append(f"storey {i}: {name} off by {d:.1f} mm")
        if bottom is not None:
            d = abs(lo[0] + shift - bottom)
            dev = max(dev, d)
            if d > tol_mm:
                res.ok = False
                res.problems.append(f"storey {i}: the flight rises the wrong way (bottom riser {d:.1f} mm from the plan's step 1 end)")
        band["max_dev_mm"] = max(band.get("max_dev_mm", 0.0), round(dev, 3))
        res.max_dev_mm = max(res.max_dev_mm, round(dev, 3))


def kesit_denetle(plan_path: Path, section_path: Path, hat_mm, storey_bands_mm, stil: dict, tol_mm: float = 1.0) -> AuditResult:
    P = plan_intervals(plan_path, hat_mm)
    S = section_intervals(section_path, stil, storey_bands_mm)
    res = AuditResult(ok=True, max_dev_mm=0.0)
    if len(P) != len(S):
        res.ok = False
        res.problems.append(f"storeys: plan {len(P)} vs section bands {len(S)}")
        return res
    # one global offset for the whole section: the candidate that matches the most interval ends over ALL storeys
    # (anchoring on a single interval was fragile — measured on the fictional house, cut through a door)
    cands = {round(p[0] - s[0], 3) for ps, ss in zip(P, S) for p in ps for s in ss}
    def score(sh):
        return sum(1 for ps, ss in zip(P, S) for a, b in ps
                   if any(abs(a - (c + sh)) <= tol_mm and abs(b - (d + sh)) <= tol_mm for c, d in ss))
    shift = max(cands, key=score) if cands else 0.0
    for i, (p, s) in enumerate(zip(P, S)):
        band = {"storey": i, "plan": len(p), "section": len(s), "max_dev_mm": 0.0}
        if not p and not s:
            res.bands.append(band)
            continue
        if not p or not s:
            res.ok = False
            res.problems.append(f"storey {i}: plan {len(p)} intervals, section {len(s)}")
            res.bands.append(band)
            continue
        s2 = [(a + shift, b + shift) for a, b in s]
        for name, A, B in (("plan", p, s2), ("section", s2, p)):
            for a, b in A:
                best = min(B, key=lambda q: abs(q[0] - a) + abs(q[1] - b))
                d = max(abs(best[0] - a), abs(best[1] - b))
                band["max_dev_mm"] = max(band["max_dev_mm"], round(d, 3))
                if d > tol_mm:
                    res.ok = False
                    res.problems.append(f"storey {i}: {name} interval {a:.1f}–{b:.1f} mm has no counterpart within {tol_mm} mm (off by {d:.1f})")
        res.max_dev_mm = max(res.max_dev_mm, band["max_dev_mm"])
        res.bands.append(band)
    _stair_checks(res, plan_path, section_path, hat_mm, storey_bands_mm, stil, shift, tol_mm)
    return res


# ---------------------------------------------------------------------------------------------------------------
# V1 · Elevation audit: openings on each FACADE file against the raw plan, at 1 mm.
#
#   plan channel       openings = polygons lying inside another polygon (>= 95 % of their area) with a door/window
#                      tag nearby (the audit's own rule, as for doors in sections). Visibility from the viewer's line
#                      by ray casting in each storey: a ray from the line into the building sees an opening when the
#                      first solid it meets is that opening's wall face. An opening is drawn when at least
#                      (1 - ortulme_orani) of its rays see it, and not when it is seen edge-on (projected width below
#                      kenar_gorunum_orani of its width). Both ratios are declarations of the style catalog.
#   elevation channel  closed polygons on the elevation's opening layers (front / beyond / far), assigned to a storey
#                      by their mid height.
#   frame              the line is the elevation's own projection line (model mm), as for sections; one shift for the
#                      whole facade from the WALL envelope (audit's elongated rule: corner columns are not facade).
# ---------------------------------------------------------------------------------------------------------------
TAG_NEAR_MM = 2000.0
RAYS = 21


def _plan_openings(plan_path: Path, unit):
    """Rule (a) on the DRAWN closed polygons (as before V7), plus the openings of rules b-d (dogrula/ham_plan.py)."""
    doc = ezdxf.readfile(str(plan_path))
    tags = [Point(e.dxf.insert.x, e.dxf.insert.y) for e in doc.modelspace().query("TEXT") if _TAG.match(e.dxf.text or "")]
    _, _, _, _, drawn, extra = _plan_frames(plan_path)
    out = []
    for polys, more in zip(drawn, extra):
        ops = []
        for h in polys:
            inside = _spans(h) and any(o is not h and o.area > h.area and o.intersection(h).area >= 0.95 * h.area for o in polys)
            if inside and tags and min(t.distance(h.centroid) for t in tags) * unit <= TAG_NEAR_MM:
                ops.append(h)
        out.append(ops + [m for m in more if not any(m is o for o in ops)])
    return out


def plan_facade_openings(plan_path: Path, hat_mm, stil: dict) -> tuple[list[list[tuple[float, float]]], float]:
    """-> (visible opening intervals per storey, mm along the line; the wall envelope's min u over all storeys)."""
    import math
    unit, content, _, lines, walls, _ = _storey_lines(plan_path, hat_mm)
    openings = _plan_openings(plan_path, unit)
    hide = float(stil["gorunus"]["ortulme_orani"])
    edge = float(stil["gorunus"]["kenar_gorunum_orani"])
    out, emin = [], math.inf
    for line, polys, ops, ws in zip(lines, content, openings, walls):
        (ax, ay), (bx, by) = line.coords[0], line.coords[-1]
        L = math.hypot(bx - ax, by - ay)
        tx, ty = (bx - ax) / L, (by - ay) / L
        solid = unary_union(polys)
        c = solid.centroid
        nx, ny = -ty, tx
        if (c.x - ax) * nx + (c.y - ay) * ny < 0:     # ray direction: from the line into the building
            nx, ny = -nx, -ny
        far = 10 * L + 1e6
        for w in ws:
            emin = min(emin, min(line.project(Point(q)) for q in w.exterior.coords) * unit)
        iv = []
        for o in ops:
            us = [line.project(Point(q)) for q in o.exterior.coords]
            u0, u1 = min(us), max(us)
            r = o.minimum_rotated_rectangle
            xs, ys = r.exterior.xy
            width = max(math.hypot(xs[1] - xs[0], ys[1] - ys[0]), math.hypot(xs[2] - xs[1], ys[2] - ys[1]))
            if (u1 - u0) < edge * width:
                continue                                  # seen edge-on
            seen = hit = 0
            for i in range(RAYS):
                u = u0 + (u1 - u0) * (i + 0.5) / RAYS
                px, py = ax + tx * u, ay + ty * u
                ray = LineString([(px, py), (px + nx * far, py + ny * far)])
                ho = ray.intersection(o)
                if ho.is_empty:
                    continue
                hit += 1
                d_o = min(Point(q).distance(Point(px, py)) for g in getattr(ho, "geoms", [ho]) for q in g.coords)
                hs = ray.intersection(solid)
                d_s = min(Point(q).distance(Point(px, py)) for g in getattr(hs, "geoms", [hs]) for q in g.coords)
                if (d_o - d_s) * unit <= 1.0:
                    seen += 1
            if hit and seen >= (1.0 - hide) * hit:
                iv.append((u0 * unit, u1 * unit))
        out.append(sorted(iv))
    return out, emin


def elevation_openings(elev_path: Path, stil: dict, storey_bands_mm) -> tuple[list[list[tuple[float, float]]], float]:
    """-> (opening intervals per storey band, mm; the facade outline's min u)."""
    doc = ezdxf.readfile(str(elev_path))
    unit = _UNITS_MM.get(int(doc.header.get("$INSUNITS", 0)), 10.0)
    op_layers = {katman(stil, "gorunus", k)[0] for k in ("dograma", "arkada", "uzak")}
    outline = katman(stil, "gorunus", "kutle")[0]
    out: list[list[tuple[float, float]]] = [[] for _ in storey_bands_mm]
    umin = None
    for layer, g in _closed_polys(doc.modelspace()):
        x0, y0, x1, y1 = (v * unit for v in g.bounds)
        if layer == outline:
            umin = x0 if umin is None else min(umin, x0)
        if layer not in op_layers:
            continue
        zm = (y0 + y1) / 2
        for i, (z0, z1) in enumerate(storey_bands_mm):
            if z0 <= zm < z1:
                out[i].append((x0, x1))
    return [sorted(o) for o in out], (umin if umin is not None else 0.0)


def gorunus_denetle(plan_path: Path, elev_path: Path, hat_mm, storey_bands_mm, stil: dict, tol_mm: float = 1.0) -> AuditResult:
    P, pmin = plan_facade_openings(plan_path, hat_mm, stil)
    E, emin = elevation_openings(elev_path, stil, storey_bands_mm)
    res = AuditResult(ok=True, max_dev_mm=0.0)
    if len(P) != len(E):
        res.ok = False
        res.problems.append(f"storeys: plan {len(P)} vs elevation bands {len(E)}")
        return res
    shift = pmin - emin
    for i, (p, e) in enumerate(zip(P, E)):
        band = {"storey": i, "plan": len(p), "elevation": len(e), "max_dev_mm": 0.0}
        e2 = [(a + shift, b + shift) for a, b in e]
        for name, A, B in (("plan", p, e2), ("elevation", e2, p)):
            for a, b in A:
                if not B:
                    res.ok = False
                    res.problems.append(f"storey {i}: {name} opening {a:.1f}–{b:.1f} mm has no counterpart")
                    continue
                best = min(B, key=lambda q: abs(q[0] - a) + abs(q[1] - b))
                d = max(abs(best[0] - a), abs(best[1] - b))
                band["max_dev_mm"] = max(band["max_dev_mm"], round(d, 3))
                if d > tol_mm:
                    res.ok = False
                    res.problems.append(f"storey {i}: {name} opening {a:.1f}–{b:.1f} mm has no counterpart within {tol_mm} mm (off by {d:.1f})")
        if len(p) != len(e):
            res.ok = False
            res.problems.append(f"storey {i}: plan {len(p)} visible openings, elevation {len(e)}")
        res.max_dev_mm = max(res.max_dev_mm, band["max_dev_mm"])
        res.bands.append(band)
    return res


# ---------------------------------------------------------------------------------------------------------------
# V2 · Roof-plan audit: the eaves outline in the roof-plan FILE against the raw plan's top-storey outline offset by
# the DECLARED eaves width (mitre corners), at 1 mm. The top storey is the last floor frame of the plan; its outline
# is the exterior of the union of every closed polygon in that frame (no classification).
# ---------------------------------------------------------------------------------------------------------------
# 0.1 mm drafting noise leaves sub-mm zigzags at the outline's corners, and a mitre buffer turns such a zigzag at a
# reflex corner into a 90 mm chamfer (audit bench messy cases 9, 15, 19: roof plan 8-21 mm off). Twice the noise.
_DENOISE_MM = 0.2


def cati_denetle(plan_path: Path, roof_path: Path, sacak_mm: float, stil: dict, tol_mm: float = 1.0) -> AuditResult:
    from shapely.affinity import scale, translate
    unit, content, _, _, _, frames_t = _storey_lines(plan_path, ((0.0, 0.0), (1.0, 0.0)))
    res = AuditResult(ok=True, max_dev_mm=0.0)
    # the outline rules are DECLARATIONS shared with the model (kurallar/degismez.yaml): closing, opening, Douglas-Peucker.
    # They decide what "the outline" is (doors stay open, column corners are not eaves corners); the audit applies them
    # to the RAW plan itself, so what is tested is the roof generation (offset, mitre corners, frame), not the reader.
    import yaml
    rules = yaml.safe_load((Path(__file__).resolve().parents[1] / "kurallar" / "degismez.yaml").read_text(encoding="utf-8"))["dis_hat"]
    k, a, dp = (float(rules[x]) / unit for x in ("kapatma_mm", "acma_mm", "sadelestirme_mm"))
    mit = dict(join_style=2, mitre_limit=10.0)
    top = unary_union(content[-1]).simplify(_DENOISE_MM / unit).buffer(k, **mit).buffer(-k, **mit)
    outline = Polygon(max(getattr(top, "geoms", [top]), key=lambda g: g.area).exterior)
    if a > 0:
        op = outline.buffer(-a, **mit).buffer(a, **mit)
        outline = Polygon(max(getattr(op, "geoms", [op]), key=lambda g: g.area).exterior)
    outline = outline.simplify(dp, preserve_topology=True)
    expected = outline.buffer(sacak_mm / unit, join_style=2, mitre_limit=10.0) if sacak_mm > 0 else outline
    ox, oy = frames_t[-1]
    expected = scale(translate(expected, -ox, -oy), unit, unit, origin=(0, 0))       # -> model mm
    doc = ezdxf.readfile(str(roof_path))
    runit = _UNITS_MM.get(int(doc.header.get("$INSUNITS", 0)), 10.0)
    layer = katman(stil, "cati_plani", "oluk")[0]
    eaves = [scale(g, runit, runit, origin=(0, 0)) for lay, g in _closed_polys(doc.modelspace()) if lay == layer]
    if not eaves:
        res.ok = False
        res.problems.append("roof plan has no eaves outline")
        return res
    drawn = unary_union(eaves)
    d = drawn.exterior.hausdorff_distance(expected.exterior) if drawn.geom_type == "Polygon" else float("inf")
    res.max_dev_mm = round(d, 3)
    res.bands.append({"storey": len(content) - 1, "eaves_mm": sacak_mm, "hausdorff_mm": res.max_dev_mm})
    if d > tol_mm:
        res.ok = False
        res.problems.append(f"eaves outline {d:.1f} mm from the plan outline offset by {sacak_mm:.0f} mm")
    return res
