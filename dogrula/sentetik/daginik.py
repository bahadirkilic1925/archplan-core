"""Drafting clutter that real office drafts carry and a clean generator does not (benchmark rows `clutter`, `messy`).

Everything added here is something the reader must IGNORE: none of it is a wall, column or opening.

  - structural grid: axis LINEs through every column centre, in both directions, running past the building by
    1.5 m, with bubble CIRCLEs and grid letters/numbers at the ends
  - linear DIMENSION entities along the outer walls
  - solid HATCH inside every column (concrete fill)
  - furniture as BLOCK INSERTs (bed, table, chairs) inside rooms
  - area labels ("12,40 m²") and a general note under each plan

Not covered (known gaps, see docs/ROADMAP.md): furniture drawn as exploded polylines, duplicate copies of a storey
sheet, external references.
"""
from __future__ import annotations

import random

from shapely.geometry import Polygon
from shapely.ops import unary_union

GRID_OVERRUN_MM = 1500.0
BUBBLE_MM = 400.0


def _poly(e) -> Polygon:
    return Polygon([(x, y) for x, y in e.get_points("xy")])


PARTS = ("axis", "dim", "hatch", "furniture", "text")


def add_clutter(doc, rng: random.Random, unit_mm: float, layers: dict[str, str] | None = None,
                parts: tuple[str, ...] = PARTS) -> dict:
    """Add clutter to every storey sheet. `unit_mm` = millimetres per drawing unit. `layers` maps the roles
    WALL/COLUMN/FRAME to layer names as written by `dxf_yaz` (default DUVAR/KOLON/CERCEVE). Returns counts."""
    L = {"WALL": "DUVAR", "COLUMN": "KOLON", "FRAME": "CERCEVE", **(layers or {})}
    msp = doc.modelspace()
    u = 1.0 / unit_mm                       # drawing units per mm
    n = {"axis": 0, "dim": 0, "hatch": 0, "furniture": 0, "text": 0}

    if "MOBILYA" not in doc.blocks:
        blk = doc.blocks.new("MOBILYA")
        blk.add_lwpolyline([(0, 0), (1600 * u, 0), (1600 * u, 2000 * u), (0, 2000 * u)], close=True)   # bed
        blk.add_lwpolyline([(100 * u, 1500 * u), (700 * u, 1500 * u), (700 * u, 1900 * u), (100 * u, 1900 * u)], close=True)
        blk.add_lwpolyline([(900 * u, 1500 * u), (1500 * u, 1500 * u), (1500 * u, 1900 * u), (900 * u, 1900 * u)], close=True)
        blk.add_circle((800 * u, -600 * u), 450 * u)                                                     # round table
        for dx in (-650, 650):
            blk.add_lwpolyline([((800 + dx - 225) * u, -825 * u), ((800 + dx + 225) * u, -825 * u),
                                ((800 + dx + 225) * u, -375 * u), ((800 + dx - 225) * u, -375 * u)], close=True)   # chairs

    frames = [_poly(e) for e in msp.query("LWPOLYLINE") if e.dxf.layer == L["FRAME"]]
    walls = [_poly(e) for e in msp.query("LWPOLYLINE") if e.dxf.layer == L["WALL"]]
    cols = [(e, _poly(e)) for e in msp.query("LWPOLYLINE") if e.dxf.layer == L["COLUMN"]]
    for fr in frames:
        my_walls = [w for w in walls if fr.contains(w.centroid)]
        my_cols = [g for _, g in cols if fr.contains(g.centroid)]
        if not my_walls:
            continue
        body = unary_union(my_walls + my_cols)   # columns close the corners: rooms are holes of both
        x0, y0, x1, y1 = body.bounds
        o = GRID_OVERRUN_MM * u
        xs = sorted({round(g.centroid.x, 6) for g in my_cols})
        ys = sorted({round(g.centroid.y, 6) for g in my_cols})
        for i, x in enumerate(xs if "axis" in parts else []):
            msp.add_line((x, y0 - o), (x, y1 + o), dxfattribs={"layer": "AKS"})
            msp.add_circle((x, y1 + o + BUBBLE_MM * u / 2), BUBBLE_MM * u / 2, dxfattribs={"layer": "AKS"})
            msp.add_text(str(i + 1), dxfattribs={"layer": "AKS", "height": 200 * u}).set_placement((x, y1 + o + BUBBLE_MM * u / 2))
            n["axis"] += 1
        for i, y in enumerate(ys if "axis" in parts else []):
            msp.add_line((x0 - o, y), (x1 + o, y), dxfattribs={"layer": "AKS"})
            msp.add_circle((x0 - o - BUBBLE_MM * u / 2, y), BUBBLE_MM * u / 2, dxfattribs={"layer": "AKS"})
            msp.add_text("ABCDEFGHJK"[i % 10], dxfattribs={"layer": "AKS", "height": 200 * u}).set_placement((x0 - o - BUBBLE_MM * u / 2, y))
            n["axis"] += 1
        # dimensions along the bottom and left outer faces
        if "dim" in parts:
            d = msp.add_linear_dim(base=(x0, y0 - 800 * u), p1=(x0, y0), p2=(x1, y0), dxfattribs={"layer": "OLCU"})
            d.render(); n["dim"] += 1
            d = msp.add_linear_dim(base=(x0 - 800 * u, y0), p1=(x0, y0), p2=(x0, y1), angle=90, dxfattribs={"layer": "OLCU"})
            d.render(); n["dim"] += 1
        # concrete fill in columns
        for g in (my_cols if "hatch" in parts else []):
            h = msp.add_hatch(color=8, dxfattribs={"layer": "TARAMA"})
            h.paths.add_polyline_path(list(g.exterior.coords)[:-1], is_closed=True)
            n["hatch"] += 1
        # furniture and area labels in rooms (holes of the wall body)
        holes = [Polygon(h) for g in getattr(body, "geoms", [body]) for h in g.interiors]
        for h in holes:
            c = h.representative_point()
            hx0, hy0, hx1, hy1 = h.bounds
            if "furniture" in parts and (hx1 - hx0) / u > 3000 and (hy1 - hy0) / u > 3200:
                ins = (hx0 + 300 * u, hy0 + 1200 * u)
                msp.add_blockref("MOBILYA", ins, dxfattribs={"layer": "MOBILYA"})
                n["furniture"] += 1
            if "text" not in parts:
                continue
            area = h.area / (u * u) / 1e6
            msp.add_text(f"{area:.2f} m²".replace(".", ","), dxfattribs={"layer": "YAZI", "height": 150 * u}
                         ).set_placement((c.x, c.y - 400 * u))
            n["text"] += 1
        if "text" in parts:
            msp.add_text("NOT: ÖLÇÜLER YERİNDE KONTROL EDİLECEKTİR", dxfattribs={"layer": "YAZI", "height": 200 * u}
                         ).set_placement((x0, y0 - 2500 * u))
            n["text"] += 1
    return n
