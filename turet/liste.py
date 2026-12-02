"""Schedules from the model: door/window schedule and room area table (P7). The model is the only input; no DXF is
read here.

Door/window schedule
  One row per TYPE: openings of the same kind with the same width, height and sill (to the millimetre) share a type.
  Width is measured along the axis of the wall the opening sits in (not the longer side of its footprint, which is the
  wall thickness for a narrow opening in a thick wall). Sill is measured from the storey level. Types are named
  D1, D2 ... (doors), W1 ... (windows), O1 ... (openings without a leaf), ordered by width, then height, then sill, so
  the same building always gets the same marks. The drafter's own tag text (K1, P3) is not kept in the model; when
  it is, it should be listed next to the type.

Room area table
  Net area of each room = the area of its boundary as read (inside faces of walls and columns, holes excluded).
  Gross storey area = the area of the storey outline. Both in m², rounded to 0.01 m². No regulation-specific rules
  (what counts as usable area, balconies at half, etc.): those differ by jurisdiction and are left to the user.
"""
from __future__ import annotations

import csv
import math
from dataclasses import dataclass, field
from pathlib import Path

from bina.geometri.cokgen import shapely_e
from bina.sema import Bina

_PREFIX = {"kapi": "D", "pencere": "W", "aciklik": "O"}
_NAME = {"kapi": "door", "pencere": "window", "aciklik": "opening"}


@dataclass
class OpeningType:
    mark: str
    kind: str              # door | window | opening
    width_mm: int
    height_mm: int
    sill_mm: int
    per_storey: dict[int, int] = field(default_factory=dict)
    ids: list[str] = field(default_factory=list)

    @property
    def total(self) -> int:
        return sum(self.per_storey.values())


def _wall_axis(poly) -> tuple[float, float]:
    c = list(poly.exterior.coords)[:-1]
    a, b = max(((c[i], c[(i + 1) % len(c)]) for i in range(len(c))), key=lambda ab: math.dist(*ab))
    L = math.dist(a, b)
    return (b[0] - a[0]) / L, (b[1] - a[1]) / L


def opening_schedule(bina: Bina) -> list[OpeningType]:
    types: dict[tuple, OpeningType] = {}
    for k in bina.katlar:
        walls = {d.id: shapely_e(d.prizma.taban) for d in k.duvarlar}
        for b in k.bosluklar:
            g = shapely_e(b.prizma.taban)
            w = walls.get(b.duvar_id)
            tx, ty = _wall_axis(w if w is not None else g)
            us = [x * tx + y * ty for x, y in g.exterior.coords]
            key = (b.tur, round(max(us) - min(us)), round(b.prizma.yukseklik), round(b.prizma.z0 - k.kot))
            t = types.setdefault(key, OpeningType("", _NAME[b.tur], *key[1:]))
            t.per_storey[k.no] = t.per_storey.get(k.no, 0) + 1
            t.ids.append(b.id)
    out = []
    for tur in ("kapi", "pencere", "aciklik"):
        rows = sorted((t for key, t in types.items() if key[0] == tur), key=lambda t: (t.width_mm, t.height_mm, t.sill_mm))
        for i, t in enumerate(rows, 1):
            t.mark = f"{_PREFIX[tur]}{i}"
            out.append(t)
    return out


@dataclass
class RoomArea:
    storey: int
    room: str
    name: str
    net_m2: float


def area_table(bina: Bina) -> tuple[list[RoomArea], dict[int, dict]]:
    """-> (rooms, per-storey totals {no: {"net_m2", "gross_m2", "rooms"}})."""
    rooms, totals = [], {}
    for k in bina.katlar:
        rs = [RoomArea(k.no, m.id, m.ad or "", round(shapely_e(m.sinir).area / 1e6, 2)) for m in k.mahaller]
        rooms += rs
        totals[k.no] = {"rooms": len(rs), "net_m2": round(sum(shapely_e(m.sinir).area for m in k.mahaller) / 1e6, 2),
                        "gross_m2": round(shapely_e(k.dis_hat).area / 1e6, 2)}
    return rooms, totals


def write_csv(bina: Bina, out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    sched = opening_schedule(bina)
    storeys = [k.no for k in bina.katlar]
    with open(out / "50_opening_schedule.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["mark", "kind", "width_mm", "height_mm", "sill_mm"] + [f"storey_{n}" for n in storeys] + ["total"])
        for t in sched:
            w.writerow([t.mark, t.kind, t.width_mm, t.height_mm, t.sill_mm] + [t.per_storey.get(n, 0) for n in storeys] + [t.total])
    rooms, totals = area_table(bina)
    with open(out / "51_room_areas.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["storey", "room", "name", "net_m2"])
        for r in rooms:
            w.writerow([r.storey, r.room, r.name, f"{r.net_m2:.2f}"])
        for n, tot in totals.items():
            w.writerow([n, "TOTAL NET", "", f"{tot['net_m2']:.2f}"])
            w.writerow([n, "GROSS (outline)", "", f"{tot['gross_m2']:.2f}"])
    return {"opening_types": len(sched), "openings": sum(t.total for t in sched), "rooms": len(rooms),
            "net_m2": round(sum(t["net_m2"] for t in totals.values()), 2),
            "gross_m2": round(sum(t["gross_m2"] for t in totals.values()), 2)}


def write_dxf(bina: Bina, yol: Path, h_mm: float = 250.0) -> None:
    """Both tables on one sheet, as LINE grid + TEXT (cm units like every other output)."""
    from turet.dxf_cikti import Cizim
    c = Cizim("cm")
    c.katman("A-ANNO-SCHD", 18, 7)
    c.katman("A-ANNO-TEXT", -3, 3)
    row_h, x0 = h_mm * 2.0, 0.0

    def table(title, header, rows, widths, y_top):
        c.yazi(title, x0, y_top + row_h * 0.6, h_mm * 1.4, "A-ANNO-TEXT")
        allrows = [header] + rows
        W = sum(widths)
        for i in range(len(allrows) + 1):
            c.cizgi(x0, y_top - i * row_h, x0 + W, y_top - i * row_h, "A-ANNO-SCHD")
        x = x0
        for wd in widths + [0]:
            c.cizgi(x, y_top, x, y_top - len(allrows) * row_h, "A-ANNO-SCHD")
            x += wd
        for i, r in enumerate(allrows):
            x = x0
            for cell, wd in zip(r, widths):
                c.yazi(str(cell), x + h_mm * 0.4, y_top - (i + 1) * row_h + h_mm * 0.5, h_mm, "A-ANNO-TEXT")
                x += wd
        return y_top - (len(allrows) + 3) * row_h

    storeys = [k.no for k in bina.katlar]
    sched = opening_schedule(bina)
    y = table("DOOR / WINDOW SCHEDULE", ["mark", "kind", "width", "height", "sill"] + [f"st {n}" for n in storeys] + ["total"],
              [[t.mark, t.kind, t.width_mm, t.height_mm, t.sill_mm] + [t.per_storey.get(n, 0) for n in storeys] + [t.total]
               for t in sched],
              [1500, 2500, 1500, 1500, 1500] + [1200] * len(storeys) + [1300], 0.0)
    rooms, totals = area_table(bina)
    rows = [[r.storey, r.room, r.name, f"{r.net_m2:.2f}"] for r in rooms]
    rows += [[n, "TOTAL NET", "", f"{t['net_m2']:.2f}"] for n, t in totals.items()]
    rows += [[n, "GROSS (outline)", "", f"{t['gross_m2']:.2f}"] for n, t in totals.items()]
    table("ROOM AREAS (m2)", ["storey", "room", "name", "net"], rows, [1300, 3500, 3000, 1500], y)
    c.kaydet(yol)
