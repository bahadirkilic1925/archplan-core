"""Cokgen ↔ shapely köprüsü. Bütün çokgen cebiri buradan geçer."""
from __future__ import annotations

from shapely import BufferCapStyle, BufferJoinStyle
from shapely.geometry import MultiPolygon, Polygon
from shapely.ops import unary_union

from bina.sema import Cokgen, Nokta2


def shapely_e(c: Cokgen) -> Polygon:
    return Polygon([(p.x, p.y) for p in c.dis], [[(p.x, p.y) for p in d] for d in c.delikler])


def _halka(coords) -> list[Nokta2]:
    pts = list(coords)
    if pts[0] == pts[-1]:
        pts = pts[:-1]
    return [Nokta2(x=x, y=y) for x, y in pts]


def shapely_den(p: Polygon) -> Cokgen:
    p = p.simplify(0.0)  # eşdoğrusal ara noktaları at
    return Cokgen(dis=_halka(p.exterior.coords), delikler=[_halka(i.coords) for i in p.interiors])


def alan(c: Cokgen) -> float:
    return float(shapely_e(c).area)


def birlesim(cs: list[Cokgen]) -> list[Cokgen]:
    u = unary_union([shapely_e(c) for c in cs])
    if u.is_empty:
        return []
    if isinstance(u, MultiPolygon):
        return [shapely_den(g) for g in u.geoms]
    return [shapely_den(u)]


def ofset(c: Cokgen, d: float) -> Cokgen:
    b = shapely_e(c).buffer(d, join_style=BufferJoinStyle.mitre, cap_style=BufferCapStyle.square, mitre_limit=10.0)
    if isinstance(b, MultiPolygon):
        b = max(b.geoms, key=lambda g: g.area)
    return shapely_den(b)


def kesisim_alani(a: Cokgen, b: Cokgen) -> float:
    return float(shapely_e(a).intersection(shapely_e(b)).area)


def icinde(ic: Cokgen, dis: Cokgen, pay: float = 0.0) -> bool:
    kap = shapely_e(dis).buffer(pay) if pay else shapely_e(dis)
    return bool(kap.covers(shapely_e(ic)))
