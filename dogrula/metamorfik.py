"""Metamorfik dönüşümler: aynı binanın döndürülmüş/aynalanmış/ötelenmiş hâli aynı kesiti vermeli."""
from __future__ import annotations

import math
from collections.abc import Callable

from bina.geometri.prizma import Hat, KesitParca
from bina.sema import Bina, Cokgen, Nokta2, Nokta3, Prizma

F2 = Callable[[float, float], tuple[float, float]]


def _n2(p: Nokta2, f: F2) -> Nokta2:
    x, y = f(p.x, p.y)
    return Nokta2(x=x, y=y)


def _n3(p: Nokta3, f: F2) -> Nokta3:
    x, y = f(p.x, p.y)
    return Nokta3(x=x, y=y, z=p.z)


def _cokgen(c: Cokgen, f: F2) -> Cokgen:
    return Cokgen(dis=[_n2(p, f) for p in c.dis], delikler=[[_n2(p, f) for p in d] for d in c.delikler])


def _prizma(p: Prizma, f: F2) -> Prizma:
    return Prizma(taban=_cokgen(p.taban, f), z0=p.z0, yukseklik=p.yukseklik)


def noktalar_uzerinde(bina: Bina, f: F2) -> Bina:
    d = bina.model_dump()
    for kat, kat_d in zip(bina.katlar, d["katlar"]):
        kat_d["dis_hat"] = _cokgen(kat.dis_hat, f).model_dump()
        if kat.pafta_kutu is not None:
            kat_d["pafta_kutu"] = _cokgen(kat.pafta_kutu, f).model_dump()
        for alan_adi in ("duvarlar", "kolonlar", "kirisler", "dosemeler", "bosluklar", "merdivenler"):
            for oge, oge_d in zip(getattr(kat, alan_adi), kat_d[alan_adi]):
                oge_d["prizma"] = _prizma(oge.prizma, f).model_dump()
                if getattr(oge, "kaba_prizma", None) is not None:
                    oge_d["kaba_prizma"] = _prizma(oge.kaba_prizma, f).model_dump()
                if getattr(oge, "rihtlar", None):
                    oge_d["rihtlar"] = [{"a": _n2(r.a, f).model_dump(), "b": _n2(r.b, f).model_dump()} for r in oge.rihtlar]
        for m, m_d in zip(kat.mahaller, kat_d["mahaller"]):
            m_d["sinir"] = _cokgen(m.sinir, f).model_dump()
    if bina.cati:
        for y, y_d in zip(bina.cati.yuzeyler, d["cati"]["yuzeyler"]):
            y_d["koseler"] = [_n3(k, f).model_dump() for k in y.koseler]
    return Bina.model_validate(d)


def dondur(bina: Bina, derece: float, merkez: tuple[float, float] = (0.0, 0.0)) -> Bina:
    r = math.radians(derece)
    cx, cy = merkez
    c, s = math.cos(r), math.sin(r)
    return noktalar_uzerinde(bina, lambda x, y: (cx + (x - cx) * c - (y - cy) * s, cy + (x - cx) * s + (y - cy) * c))


def aynala(bina: Bina, eksen: str) -> Bina:
    if eksen == "x":
        return noktalar_uzerinde(bina, lambda x, y: (x, -y))
    if eksen == "y":
        return noktalar_uzerinde(bina, lambda x, y: (-x, y))
    raise ValueError(eksen)


def otele(bina: Bina, dx: float, dy: float) -> Bina:
    return noktalar_uzerinde(bina, lambda x, y: (x + dx, y + dy))


def hat_donustur(hat: Hat, f: F2) -> Hat:
    return Hat(a=_n2(hat.a, f), b=_n2(hat.b, f))


def genislikler(parcalar: list[KesitParca]) -> list[tuple[str, float, float, float]]:
    return sorted((p.eleman_id, round(p.dik.u1 - p.dik.u0, 1), p.dik.z0, p.dik.z1) for p in parcalar)
