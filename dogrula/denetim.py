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

Conventions the audit shares with the pipeline, stated explicitly (they are declarations, not readings):
  * storey heights come from the project declaration;
  * storeys are aligned by the centre of their envelope (the reader asks a question about this);
  * the plan's unit comes from $INSUNITS of the plan file (the reader infers it from geometry instead).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import ezdxf
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from turet.stil import katman

_UNITS_MM = {4: 1.0, 5: 10.0, 6: 1000.0}
SAMPLE_ABOVE_FLOOR_MM = 10.0
_TAG = re.compile(r"^\s*[KP]\d*\s+\d+(?:[.,]\d+)?\s*/\s*\d", re.I)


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


def _plan_frames(plan_path: Path):
    """Floor frames of the raw plan: the largest polygons that contain other polygons, left to right."""
    doc = ezdxf.readfile(str(plan_path))
    unit = _UNITS_MM.get(int(doc.header.get("$INSUNITS", 0)))
    polys = [g for _, g in _closed_polys(doc.modelspace())]
    frames = [g for g in polys if sum(1 for h in polys if h is not g and g.contains(h)) >= 3]
    frames = [f for f in frames if not any(o is not f and f.contains(o) for o in frames)]
    frames.sort(key=lambda f: f.bounds[0])
    content = [[h for h in polys if f.contains(h) and h not in frames] for f in frames]
    # doors: a polygon lying inside another polygon whose nearest plan tag reads "K<n> w/h" (door tag).
    # Read here from the raw TEXT, independently of the reader.
    tags = [(Point(e.dxf.insert.x, e.dxf.insert.y), e.dxf.text) for e in doc.modelspace().query("TEXT")
            if _TAG.match(e.dxf.text or "")]
    doors = []
    for polys_f in content:
        d = []
        for h in polys_f:
            if any(o is not h and o.area > h.area and o.intersection(h).area >= 0.95 * h.area for o in polys_f) and tags:
                near = min(tags, key=lambda t: t[0].distance(h.centroid))
                if near[1].strip().upper().startswith("K"):
                    d.append(h)
        doors.append(d)
    return unit, frames, content, doors


def plan_intervals(plan_path: Path, hat_mm: tuple[tuple[float, float], tuple[float, float]]) -> list[list[tuple[float, float]]]:
    """Solid intervals (mm along the line) per storey, line given in model coordinates (mm)."""
    unit, frames, content, doors = _plan_frames(plan_path)
    if unit is None:
        raise ValueError("plan has no $INSUNITS; the audit does not guess units")
    envs = [unary_union(c).bounds for c in content]
    rx0, ry0, rx1, ry1 = envs[0]
    rc = ((rx0 + rx1) / 2, (ry0 + ry1) / 2)
    (ax, ay), (bx, by) = hat_mm
    out = []
    for (x0, y0, x1, y1), polys, drs in zip(envs, content, doors):
        c = ((x0 + x1) / 2, (y0 + y1) / 2)
        # model (mm) -> this floor's drawing coordinates: inverse of "floor-0 bbox-min origin + centre alignment"
        def to_dwg(px, py):
            return (px / unit + rx0 + (c[0] - rc[0]), py / unit + ry0 + (c[1] - rc[1]))
        line = LineString([to_dwg(ax, ay), to_dwg(bx, by)])
        iv = []
        solid = unary_union(polys).difference(unary_union(drs)) if drs else unary_union(polys)
        for g in getattr(solid, "geoms", [solid]):
            hit = line.intersection(g)
            for part in getattr(hit, "geoms", [hit]):
                if part.is_empty or part.length == 0:
                    continue
                s = [line.project(Point(q)) for q in part.coords]
                iv.append((min(s) * unit, max(s) * unit))
        out.append(_merge(iv, gap=0.5))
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
    for z0, z1 in storey_bands_mm:
        z = z0 + SAMPLE_ABOVE_FLOOR_MM   # a plan is a horizontal cut just above the floor: beams / door heads are not there
        iv = [(x0, x1) for x0, y0, x1, y1 in solids if y0 <= z <= y1]
        out.append(_merge(iv, gap=0.5))
    return out


def kesit_denetle(plan_path: Path, section_path: Path, hat_mm, storey_bands_mm, stil: dict, tol_mm: float = 1.0) -> AuditResult:
    P = plan_intervals(plan_path, hat_mm)
    S = section_intervals(section_path, stil, storey_bands_mm)
    res = AuditResult(ok=True, max_dev_mm=0.0)
    if len(P) != len(S):
        res.ok = False
        res.problems.append(f"storeys: plan {len(P)} vs section bands {len(S)}")
        return res
    shift = None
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
        if shift is None:   # one global offset for the whole section (fixed on storey 0)
            shift = p[0][0] - s[0][0]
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
    return res
