"""Dimension audit (G2): every DIMENSION in a section or elevation FILE is re-measured from the geometry drawn in
the same file, at 1 mm. Imports nothing from the generator (`turet`); only the layer names come from the style
catalog, as for the section audit.

Per dimension:
  text      the displayed value equals the distance between its definition points (along the dimension direction)
  anchored  each definition point lies on drawn construction geometry in the measured axis: some vertex of a
            polyline or line on a non-annotation layer is within 1 mm (a dimension pointing at nothing fails)
Per drawing:
  height    the longest vertical dimension equals the drawn construction's height (lowest to highest vertex)
  width     the horizontal dimension equals the drawn body's width (cut walls and columns / facade outline)
  chain     the vertical chain is contiguous and adds up to the overall height
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path

import ezdxf
from ezdxf.entities import MText

TOL_MM = 1.0
_NUM = re.compile(r"-?\d+(?:[.,]\d+)?")


@dataclass
class OlcuDenetim:
    ok: bool
    n: int
    max_dev_mm: float
    problems: list[str] = field(default_factory=list)


def _verts(msp, skip: set[str], only: set[str] | None = None) -> list[tuple[float, float]]:
    pts = []
    for e in msp:
        lay = e.dxf.layer
        if lay in skip or lay.startswith("A-ANNO") or (only is not None and lay not in only):
            continue
        if e.dxftype() == "LWPOLYLINE":
            pts += [(x, y) for x, y in e.get_points("xy")]
        elif e.dxftype() == "LINE":
            pts += [tuple(e.dxf.start)[:2], tuple(e.dxf.end)[:2]]
    return pts


def olcu_denetle(dxf: Path, olcu_katmani: str, govde_katmanlari: set[str], mm_per_unit: float = 10.0) -> OlcuDenetim:
    doc = ezdxf.readfile(str(dxf))
    msp = doc.modelspace()
    yapi = _verts(msp, skip={olcu_katmani})
    govde = _verts(msp, skip={olcu_katmani}, only=govde_katmanlari)
    problems, dev, dims = [], 0.0, []
    for e in msp.query("DIMENSION"):
        if e.dxf.layer != olcu_katmani:
            continue
        p1, p2 = tuple(e.dxf.defpoint2)[:2], tuple(e.dxf.defpoint3)[:2]
        a = math.radians(e.dxf.get("angle", 0.0))
        dx, dy = math.cos(a), math.sin(a)
        meas = abs((p2[0] - p1[0]) * dx + (p2[1] - p1[1]) * dy)
        blk = doc.blocks.get(e.dxf.geometry)
        texts = [str(t.plain_text()) if isinstance(t, MText) else t.dxf.text for t in blk if t.dxftype() in ("MTEXT", "TEXT")]
        m = _NUM.search(" ".join(texts))
        if not m:
            problems.append(f"dimension without a value at {p1}"); continue
        shown = float(m.group(0).replace(",", "."))
        d = abs(shown - meas) * mm_per_unit
        dev = max(dev, d)
        if d > TOL_MM:
            problems.append(f"text {shown} vs geometry {meas:.2f} ({d:.2f} mm)")
        axis = 1 if abs(dy) > abs(dx) else 0          # vertical dimension measures y, horizontal x
        for p in (p1, p2):
            near = min((abs(q[axis] - p[axis]) for q in yapi), default=math.inf) * mm_per_unit
            dev = max(dev, near)
            if near > TOL_MM:
                problems.append(f"definition point {tuple(round(c, 2) for c in p)} is {near:.2f} mm from any drawn vertex")
        dims.append((axis, min(p1[axis], p2[axis]), max(p1[axis], p2[axis]), meas))
    if yapi:
        zmin, zmax = min(q[1] for q in yapi), max(q[1] for q in yapi)
        vert = [d for d in dims if d[0] == 1]
        if vert:
            top = max(vert, key=lambda d: d[3])
            d = abs(top[3] - (zmax - zmin)) * mm_per_unit
            dev = max(dev, d)
            if d > TOL_MM:
                problems.append(f"overall height {top[3]:.2f} vs drawn {zmax - zmin:.2f}")
            chain = sorted((d for d in vert if d is not top), key=lambda d: d[1])
            if chain:
                gaps = [abs(b[1] - a[2]) for a, b in zip(chain, chain[1:])]
                total = abs(chain[-1][2] - chain[0][1] - top[3]) if chain else 0.0
                worst = max(gaps + [total]) * mm_per_unit
                dev = max(dev, worst)
                if worst > TOL_MM:
                    problems.append(f"storey chain not contiguous / does not add up ({worst:.2f} mm)")
    if govde:
        horiz = [d for d in dims if d[0] == 0]
        w = max(q[0] for q in govde) - min(q[0] for q in govde)
        for h in horiz:
            d = abs(h[3] - w) * mm_per_unit
            dev = max(dev, d)
            if d > TOL_MM:
                problems.append(f"overall width {h[3]:.2f} vs drawn body {w:.2f}")
    if not dims:
        problems.append("no dimensions")
    return OlcuDenetim(not problems, len(dims), round(dev, 3), problems)
