"""Prizma geometrisi: düşey düzlemle kesit ve eksene izdüşüm. Mesh yok, analitik."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Optional
from shapely.geometry import LineString, MultiLineString, GeometryCollection
from bina.birim import yuvarla
from bina.sema import Nokta2, Prizma, Bina
from bina.geometri.cokgen import shapely_e


@dataclass(frozen=True)
class Hat:
    """Kesit/görünüş düzleminin plan izi. Bakış yönü hattın SOL tarafıdır (a→b)."""
    a: Nokta2
    b: Nokta2

    @property
    def uzunluk(self) -> float:
        return yuvarla(((self.b.x - self.a.x) ** 2 + (self.b.y - self.a.y) ** 2) ** 0.5)

    def _birim(self) -> tuple[float, float]:
        L = ((self.b.x - self.a.x) ** 2 + (self.b.y - self.a.y) ** 2) ** 0.5
        return (self.b.x - self.a.x) / L, (self.b.y - self.a.y) / L

    def u(self, p: Nokta2) -> float:
        tx, ty = self._birim()
        return yuvarla((p.x - self.a.x) * tx + (p.y - self.a.y) * ty)

    def taraf(self, p: Nokta2) -> float:
        tx, ty = self._birim()
        return (p.x - self.a.x) * (-ty) + (p.y - self.a.y) * tx  # sol normal (−ty, tx)


@dataclass(frozen=True, order=True)
class Dikdortgen2:
    u0: float
    u1: float
    z0: float
    z1: float


def _parcalar(geom):
    if geom.is_empty:
        return []
    if isinstance(geom, LineString):
        return [geom]
    if isinstance(geom, (MultiLineString, GeometryCollection)):
        out = []
        for g in geom.geoms:
            out.extend(_parcalar(g))
        return out
    return []  # nokta teması kesit sayılmaz


def kesit(prizma: Prizma, hat: Hat) -> list[Dikdortgen2]:
    cizgi = LineString([(hat.a.x, hat.a.y), (hat.b.x, hat.b.y)])
    kesisim = cizgi.intersection(shapely_e(prizma.taban))
    out = []
    for seg in _parcalar(kesisim):
        us = sorted(hat.u(Nokta2(x=x, y=y)) for x, y in seg.coords)
        if us[-1] - us[0] <= 0:
            continue
        out.append(Dikdortgen2(u0=us[0], u1=us[-1], z0=prizma.z0, z1=prizma.ust))
    return sorted(out)


def izdusum(prizma: Prizma, hat: Hat) -> Optional[Dikdortgen2]:
    us = [hat.u(p) for p in prizma.taban.dis]
    if not us:
        return None
    return Dikdortgen2(u0=min(us), u1=max(us), z0=prizma.z0, z1=prizma.ust)


@dataclass(frozen=True)
class KesitParca:
    eleman_id: str
    tur: str
    kat_no: int
    dik: Dikdortgen2
    kesilen: bool


def _agirlik_merkezi(prizma: Prizma) -> Nokta2:
    c = shapely_e(prizma.taban).centroid
    return Nokta2(x=c.x, y=c.y)


def kesit_bina(bina: Bina, hat: Hat) -> list[KesitParca]:
    """Kesilen öğeler (kesilen=True) + hattın sol tarafında kalan öğelerin izdüşümü (kesilen=False)."""
    out: list[KesitParca] = []
    for kat in bina.katlar:
        gruplar = (("duvar", kat.duvarlar), ("kolon", kat.kolonlar), ("kiris", kat.kirisler),
                   ("doseme", kat.dosemeler), ("bosluk", kat.bosluklar), ("merdiven", kat.merdivenler))
        for tur, ogeler in gruplar:
            for o in ogeler:
                dikler = kesit(o.prizma, hat)
                if dikler:
                    out.extend(KesitParca(o.id, tur, kat.no, d, True) for d in dikler)
                elif hat.taraf(_agirlik_merkezi(o.prizma)) > 0:
                    d = izdusum(o.prizma, hat)
                    if d is not None:
                        out.append(KesitParca(o.id, tur, kat.no, d, False))
    return out
