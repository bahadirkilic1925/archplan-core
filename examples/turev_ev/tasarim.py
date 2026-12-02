"""A three-storey house ADAPTED from an architect's design, used with permission and modified.

The source was a two-storey design. It was mirrored, stretched in both directions, given an extra upper storey and
generic room names; no site, title block, names or dates were kept. It is not an existing building.

    python -m examples.turev_ev.tasarim            -> examples/turev_ev/taslak.dxf

`design.json` is the truth the pipeline output is checked against. Unlike the fictional house, the walls here come
from a real drafting session: partitions are segmented at junctions, thicknesses are 100 and 200 mm, and columns are
rectangular. The draft is written with the same defects as the fictional house: rotated, millimetres, office layer
names, vertex noise.
"""
from __future__ import annotations

import json
import math
import random
from pathlib import Path

import ezdxf

HERE = Path(__file__).resolve().parent
DESIGN = json.loads((HERE / "design.json").read_text(encoding="utf-8"))
TITLES = ["ZEMİN KAT PLANI", "1. KAT PLANI", "2. KAT PLANI", "3. KAT PLANI"]
LAYERS = {"wall": "Duvar", "column": "Kolon-Betonarme", "opening": "doğrama", "text": "Yazilar", "frame": "PAFTA"}
SHEET_GAP = 25000
DECLARATION = {"kat_yuksekligi": 3.0, "subasman": 0.6, "cati_egimi": 30, "sacak_genisligi": 0.5, "kademe": False}
SILL_M = 0.9


def _rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def _tag(o, n):
    x0, y0, x1, y1 = o["rect"]
    w = round(max(x1 - x0, y1 - y0) / 10)
    return f"{'K' if o['kind'] == 'kapi' else 'P'}{n} {w}/{round(o['height'] / 10)}"


def yaz(path: Path, rotation_deg: float = -0.7, sigma_mm: float = 0.1, seed: int = 1) -> Path:
    rng = random.Random(seed)
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 4
    for name in LAYERS.values():
        doc.layers.add(name)
    msp = doc.modelspace()
    r = math.radians(rotation_deg)
    cr, sr = math.cos(r), math.sin(r)

    def tr(x, y, noisy=True):
        nx = rng.gauss(0, sigma_mm) if (noisy and sigma_mm) else 0.0
        ny = rng.gauss(0, sigma_mm) if (noisy and sigma_mm) else 0.0
        return (x * cr - y * sr + nx, x * sr + y * cr + ny)

    def poly(pts, layer, dx):
        msp.add_lwpolyline([tr(x + dx, y) for x, y in pts], close=True, dxfattribs={"layer": layer})

    def text(s, x, y, h, dx):
        msp.add_text(s, dxfattribs={"layer": LAYERS["text"], "height": h, "rotation": rotation_deg}
                     ).set_placement(tr(x + dx, y, noisy=False))

    for i, st in enumerate(DESIGN["storeys"]):
        dx = i * SHEET_GAP
        for w in st["walls"]:
            poly(_rect(*w), LAYERS["wall"], dx)
        for c in st["columns"]:
            poly(_rect(*c), LAYERS["column"], dx)
        nk = np = 0
        for o in st["openings"]:
            poly(_rect(*o["rect"]), LAYERS["opening"], dx)
            if o["kind"] == "kapi":
                nk += 1; tag = _tag(o, nk)
            else:
                np += 1; tag = _tag(o, np)
            x0, y0, x1, y1 = o["rect"]
            horiz = (x1 - x0) >= (y1 - y0)
            tx, ty = ((x0 + x1) / 2, (y0 + y1) / 2 + 450) if horiz else ((x0 + x1) / 2 + 450, (y0 + y1) / 2)
            text(tag, tx, ty, 150, dx)
        for rm in st["rooms"]:
            text(rm["name"], rm["at"][0], rm["at"][1], 250, dx)
        poly(_rect(-3000, -4500, 15000, 13500), LAYERS["frame"], dx)
        text(TITLES[i], -2500, 12500, 500, dx)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(str(path))
    return path


if __name__ == "__main__":
    print(yaz(HERE / "taslak.dxf"))
