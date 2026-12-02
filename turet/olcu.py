"""Dimension lines on sections and elevations (G2), placed only where the drawing has geometry to measure.

Every dimension's two definition points sit on a vertex of the drawn geometry, so an audit can re-measure it from
the file (dogrula/olcu_denetim.py). A level that is not drawn (e.g. the plinth line on an elevation, where the
facade runs down to the ground in one piece) gets no dimension rather than one that points at nothing.

  - storey chain, left: between consecutive levels in {lowest drawn, 0, every storey level and top, roof top} that
    are drawn, so the chain spans exactly what the overall height spans (a ground slab below +-0.00 is a link)
  - overall height, further left: lowest to highest drawn point
  - overall width, below: the body's (cut walls and columns / facade outline) leftmost to rightmost point
"""
from __future__ import annotations

from dataclasses import dataclass

from bina.birim import HASSASIYET_MM
from bina.sema import Bina

DRAWN_MM = 0.5   # a level counts as drawn when some vertex lies this close to it


@dataclass(frozen=True)
class Olcu:
    p1: tuple[float, float]
    p2: tuple[float, float]
    ofset_mm: float          # along the dimension's normal: + left of a vertical dimension, + above a horizontal one
    aci: float               # 90 vertical, 0 horizontal
    tur: str                 # chain | overall_height | overall_width


def olculer(bina: Bina, cizili: list[tuple[float, float]], govde: list[tuple[float, float]], stil_grup: dict,
            ust_kot: float | None = None) -> list[Olcu]:
    """`cizili` = every drawn vertex (u, z) of the construction geometry; `govde` = vertices of the body (cut walls and
    columns, or the facade outline). Returns the dimensions to draw."""
    if not cizili or not govde:
        return []
    zs = [z for _, z in cizili]
    u_left = min(u for u, _ in govde)
    zmin, zmax = min(zs), max(zs)
    aday = {0.0, zmin, zmax} | {k.kot for k in bina.katlar} | {k.kot + k.yukseklik for k in bina.katlar}
    if ust_kot is not None:
        aday.add(ust_kot)

    def drawn(z: float) -> bool:
        return any(abs(z - q) <= DRAWN_MM for q in zs)

    seviyeler = sorted(z for z in aday if zmin - HASSASIYET_MM <= z <= zmax + HASSASIYET_MM and drawn(z))
    out: list[Olcu] = []
    zc = float(stil_grup["olcu_zincir_mm"])
    for a, b in zip(seviyeler, seviyeler[1:]):
        if b - a > HASSASIYET_MM:
            out.append(Olcu((u_left, a), (u_left, b), zc, 90.0, "chain"))
    if zmax - zmin > HASSASIYET_MM:
        out.append(Olcu((u_left, zmin), (u_left, zmax), float(stil_grup["olcu_toplam_mm"]), 90.0, "overall_height"))
    lo = min(govde, key=lambda p: p[0])
    hi = max(govde, key=lambda p: p[0])
    if hi[0] - lo[0] > HASSASIYET_MM:
        za = min(z for _, z in govde)    # dimension line below the lowest body point; defpoints are real vertices
        out.append(Olcu(lo, hi, -(float(stil_grup["olcu_alt_mm"]) + (lo[1] - za)), 0.0, "overall_width"))
    return out


def ciz(c, olcular: list[Olcu], katman_adi: str, yazi_h_mm: float) -> None:
    for o in olcular:
        c.olcu(o.p1[0], o.p1[1], o.p2[0], o.p2[1], o.ofset_mm, katman_adi, aci=o.aci, yazi_mm=yazi_h_mm)
