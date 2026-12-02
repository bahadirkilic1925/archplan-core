"""Düzlemsel 3D çokgen (çatı yüzeyi) ile düşey kesit düzleminin kesişimi ve izdüşüm."""
from __future__ import annotations

from dataclasses import dataclass

from bina.birim import HASSASIYET_MM, yuvarla
from bina.geometri.prizma import Hat
from bina.sema import CatiYuzeyi, Nokta2


@dataclass(frozen=True, order=True)
class Segment2:
    u0: float
    z0: float
    u1: float
    z1: float


def kesit_yuzey(yuzey: CatiYuzeyi, hat: Hat) -> list[Segment2]:
    """Yüzey kenarlarının düşey kesit düzlemiyle kesişim noktaları, u'ya göre sıralı, çiftlenir."""
    k = yuzey.koseler
    n = len(k)
    noktalar: list[tuple[float, float]] = []
    for i in range(n):
        p, q = k[i], k[(i + 1) % n]
        sp = hat.taraf(Nokta2(x=p.x, y=p.y))
        sq = hat.taraf(Nokta2(x=q.x, y=q.y))
        if abs(sp) <= HASSASIYET_MM and abs(sq) <= HASSASIYET_MM:
            noktalar.append((hat.u(Nokta2(x=p.x, y=p.y)), p.z))  # kenar düzlemde: iki ucu da ekle
            noktalar.append((hat.u(Nokta2(x=q.x, y=q.y)), q.z))
            continue
        if (sp > 0) == (sq > 0) and abs(sp) > HASSASIYET_MM and abs(sq) > HASSASIYET_MM:
            continue
        t = sp / (sp - sq)
        x = p.x + t * (q.x - p.x)
        y = p.y + t * (q.y - p.y)
        z = p.z + t * (q.z - p.z)
        noktalar.append((hat.u(Nokta2(x=x, y=y)), yuvarla(z)))
    tekil = sorted({(yuvarla(u), yuvarla(z)) for u, z in noktalar})
    tekil = [(u, z) for u, z in tekil if -HASSASIYET_MM <= u <= hat.uzunluk + HASSASIYET_MM]
    out = []
    for i in range(0, len(tekil) - 1, 2):
        (u0, z0), (u1, z1) = tekil[i], tekil[i + 1]
        if u1 - u0 > HASSASIYET_MM or abs(z1 - z0) > HASSASIYET_MM:
            out.append(Segment2(u0=u0, z0=z0, u1=u1, z1=z1))
    return out


def izdusum_yuzey(yuzey: CatiYuzeyi, hat: Hat) -> list[tuple[float, float]]:
    return [(hat.u(Nokta2(x=k.x, y=k.y)), k.z) for k in yuzey.koseler]
