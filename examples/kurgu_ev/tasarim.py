"""A FICTIONAL two-storey house, designed for this repository (not derived from any real project or client).

    python -m examples.kurgu_ev.tasarim            -> examples/kurgu_ev/taslak.dxf (draft plan, drafted "like an office")

Ground floor: entrance (ANTRE, a one-storey projection), living room, kitchen, study, stair. Upper floor:
three bedrooms, bathroom, stair hall. The stair is one straight flight along the east wall, rising from the north
end to the upper hall: 16 risers drawn as lines with the drafter's step numbers, 210 mm going, 1000 mm wide. Outer walls 250 mm, partitions 150 mm, 300x300 columns that continue
between storeys. Doors/windows carry Turkish drafting tags "K<n> width/height" and "P<n> width/height" in cm.

The draft is written with realistic drafting defects ON by default: the whole sheet rotated 0.4 deg, millimetre
units, office-style layer names, and vertex noise of sigma = 0.1 mm. The design itself (DESIGN) is the truth the
pipeline output is checked against.
"""
from __future__ import annotations

import math
import random
from pathlib import Path

import ezdxf

# (x0, y0, x1, y1) in mm, building coordinates; each storey listed separately
DESIGN = {
    "ZEMİN KAT PLANI": {
        "outer_walls": [(0, 0, 12000, 250), (0, 8750, 12000, 9000), (0, 0, 250, 9000), (11750, 0, 12000, 9000),
                        (4500, -1500, 4750, 0), (7250, -1500, 7500, 0), (4500, -1500, 7500, -1250)],
        "inner_walls": [(7000, 250, 7150, 8750), (7150, 5000, 11750, 5150), (9500, 5150, 9650, 8750)],
        "columns": [(0, 0), (11700, 0), (0, 8700), (11700, 8700), (6925, 0), (6925, 8700)],
        # (rect, tag, tag position)
        "openings": [((5500, -1500, 6500, -1250), "K1 100/220", (6000, -800)),
                     ((5550, 0, 6450, 250), "K2 90/210", (6000, 700)),
                     ((7000, 1500, 7150, 2400), "K3 90/210", (7600, 1950)),
                     ((7000, 6500, 7150, 7400), "K4 90/210", (7600, 6950)),
                     ((10200, 5000, 11100, 5150), "K5 90/210", (10650, 4500)),
                     ((1500, 0, 3300, 250), "P1 180/150", (2400, 700)),
                     ((8500, 0, 9700, 250), "P2 120/120", (9100, 700)),
                     ((0, 4000, 250, 5800), "P3 180/150", (700, 4900)),
                     ((2000, 8750, 3800, 9000), "P4 180/150", (2900, 8300)),
                     ((7700, 8750, 8900, 9000), "P5 120/150", (8300, 8300)),
                     ((10250, 8750, 11150, 9000), "P6 90/120", (10700, 8300)),
                     ((11750, 1800, 12000, 3000), "P7 120/120", (11300, 2400))],
        "rooms": [("SALON", (3600, 3200)), ("MUTFAK", (9400, 3200)), ("ÇALIŞMA", (8300, 6400)),
                  ("MERDİVEN", (9900, 6400)), ("ANTRE", (6000, -500))],
        # riser lines, bottom step first: (x0, x1, y); the flight rises towards -y (south) to the upper hall
        "stair": [(10650, 11650, 8550 - j * 210) for j in range(16)],
    },
    "1. KAT PLANI": {
        "outer_walls": [(0, 0, 12000, 250), (0, 8750, 12000, 9000), (0, 0, 250, 9000), (11750, 0, 12000, 9000)],
        "inner_walls": [(250, 3850, 11750, 4000), (250, 5150, 9650, 5300), (5900, 250, 6050, 3850),
                        (5000, 5300, 5150, 8750), (9500, 5300, 9650, 8750)],
        "columns": [(0, 0), (11700, 0), (0, 8700), (11700, 8700), (6925, 0), (6925, 8700)],
        "openings": [((4800, 3850, 5700, 4000), "K1 90/210", (5250, 4500)),
                     ((6800, 3850, 7700, 4000), "K2 90/210", (7250, 4500)),
                     ((3500, 5150, 4400, 5300), "K3 90/210", (3950, 4650)),
                     ((6500, 5150, 7300, 5300), "K4 80/210", (6900, 4650)),
                     ((2000, 0, 3500, 250), "P1 150/150", (2750, 700)),
                     ((8000, 0, 9500, 250), "P2 150/150", (8750, 700)),
                     ((1500, 8750, 3000, 9000), "P3 150/150", (2250, 8300)),
                     ((6900, 8750, 7700, 9000), "P4 80/80", (7300, 8300)),
                     ((10250, 8750, 11150, 9000), "P5 90/120", (10700, 8300)),
                     ((0, 6300, 250, 7500), "P6 120/150", (700, 6900)),
                     ((11750, 1500, 12000, 2700), "P7 120/150", (11300, 2100))],
        "rooms": [("YATAK ODASI 1", (1800, 2000)), ("YATAK ODASI 2", (7000, 2000)), ("YATAK ODASI 3", (1200, 7000)),
                  ("BANYO", (7300, 7000)), ("HOL", (1200, 4450))],
    },
}
COLUMN = 300
LAYERS = {"outer": "Duv_dis", "inner": "Duv_ic", "column": "betonarme", "opening": "Doğrama",
          "text": "yazı", "frame": "pafta", "stair": "merdiven"}
SHEET_GAP = 25000          # storeys drawn side by side
DECLARATION = {"kat_yuksekligi": 3.0, "subasman": 0.45, "cati_egimi": 33, "sacak_genisligi": 0.6, "kademe": False}
SILL_M = 0.9


def _rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def yaz(path: Path, rotation_deg: float = 0.4, sigma_mm: float = 0.1, seed: int = 0) -> Path:
    rng = random.Random(seed)
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 4          # millimetres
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

    for i, (title, st) in enumerate(DESIGN.items()):
        dx = i * SHEET_GAP
        for w in st["outer_walls"]:
            poly(_rect(*w), LAYERS["outer"], dx)
        for w in st["inner_walls"]:
            poly(_rect(*w), LAYERS["inner"], dx)
        for cx, cy in st["columns"]:
            poly(_rect(cx, cy, cx + COLUMN, cy + COLUMN), LAYERS["column"], dx)
        for rect, tag, (tx, ty) in st["openings"]:
            poly(_rect(*rect), LAYERS["opening"], dx)
            text(tag, tx, ty, 200, dx)
        for name, (x, y) in st["rooms"]:
            text(name, x, y, 300, dx)
        poly(_rect(-3000, -4500, 15000, 12500), LAYERS["frame"], dx)
        text(title, -2500, 11500, 500, dx)
    for i, st in enumerate(DESIGN.values()):     # stairs last: the walls keep the noise they had before (G1)
        dx = i * SHEET_GAP
        risers = st.get("stair", [])
        for j, (x0, x1, y) in enumerate(risers):  # riser lines and step numbers, as offices draw a flight
            msp.add_line(tr(x0 + dx, y), tr(x1 + dx, y), dxfattribs={"layer": LAYERS["stair"]})
            going = (risers[j + 1][2] - y) if j + 1 < len(risers) else (y - risers[j - 1][2])
            text(str(j + 1), (x0 + x1) / 2 - 60, y + going / 2 - 60, 120, dx)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(str(path))
    return path


if __name__ == "__main__":
    print(yaz(Path(__file__).resolve().parent / "taslak.dxf"))
