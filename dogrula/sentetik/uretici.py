"""Bilinen gerçekli sentetik bina üreticisi (dikdörtgen / T / L / U, kat, kademe).

Çıktı bir Bina modelidir: doğrulama bu modeli GERÇEK sayar. DXF yazımı dxf_yaz.py'de.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from shapely.geometry import MultiPolygon

from bina.geometri.cokgen import ofset, shapely_den, shapely_e
from bina.sema import Bina, Bosluk, Cokgen, Duvar, Kat, Kolon, Mahal, Merdiven, Meta, Nokta2, Prizma, Riht

META = Meta(kaynak="sentetik", guven="DOGRULANDI", yuzey="kaba_yapi")


@dataclass(frozen=True)
class Parametre:
    sekil: Literal["dikdortgen", "T", "L", "U"]
    govde: tuple[float, float]                 # (a, b) mm
    kanat: tuple[float, float] = (0.0, 0.0)    # (c, d) mm
    kat_sayisi: int = 2
    kat_yukseklik: float = 2800.0
    duvar_kalinlik: float = 200.0
    kolon: float = 300.0
    kademe: float = 0.0
    kapi: tuple[float, float] = (900.0, 2100.0)              # (genişlik, yükseklik)
    pencere: tuple[float, float, float] = (1200.0, 1400.0, 900.0)  # (genişlik, yükseklik, denizlik)
    mahal_sayisi: int = 2                                     # iç hat x ekseninde eşit şeritlere bölünür
    merdiven: tuple[int, float, float] | None = None          # (rıht sayısı, basamak genişliği, kol eni) mm; G1


def _C(*xy) -> Cokgen:
    return Cokgen(dis=[Nokta2(x=x, y=y) for x, y in xy])


def dis_hat(p: Parametre) -> Cokgen:
    a, b = p.govde
    c, d = p.kanat
    if p.sekil == "dikdortgen":
        return _C((0, 0), (a, 0), (a, b), (0, b))
    if p.sekil == "T":  # kanat üstte ortalı
        x0, x1 = (a - c) / 2, (a + c) / 2
        return _C((0, 0), (a, 0), (a, b), (x1, b), (x1, b + d), (x0, b + d), (x0, b), (0, b))
    if p.sekil == "L":  # kanat sol üstte
        return _C((0, 0), (a, 0), (a, b), (c, b), (c, b + d), (0, b + d))
    if p.sekil == "U":  # iki kanat uçlarda
        return _C((0, 0), (a, 0), (a, b + d), (a - c, b + d), (a - c, b), (c, b), (c, b + d), (0, b + d))
    raise ValueError(p.sekil)


def _ic_normal(dis: Cokgen, i: int) -> tuple[float, float]:
    """i. kenarın (dis[i]→dis[i+1]) içe bakan birim normali (yön testi: 1 mm içerideki nokta çokgende mi)."""
    pts = dis.dis
    p, q = pts[i], pts[(i + 1) % len(pts)]
    dx, dy = q.x - p.x, q.y - p.y
    L = (dx * dx + dy * dy) ** 0.5
    n = (-dy / L, dx / L)  # CCW için sol normal içe bakar
    ox, oy = (p.x + q.x) / 2 + n[0] * 1.0, (p.y + q.y) / 2 + n[1] * 1.0
    sonda = _C((ox - .1, oy - .1), (ox + .1, oy - .1), (ox + .1, oy + .1), (ox - .1, oy + .1))
    if not shapely_e(dis).contains(shapely_e(sonda)):
        n = (-n[0], -n[1])
    return n


def _duvar_taban(dis: Cokgen, i: int, t: float) -> Cokgen:
    pts = dis.dis
    p, q = pts[i], pts[(i + 1) % len(pts)]
    nx, ny = _ic_normal(dis, i)
    return _C((p.x, p.y), (q.x, q.y), (q.x + nx * t, q.y + ny * t), (p.x + nx * t, p.y + ny * t))


def _kolon_taban(dis: Cokgen, i: int, k: float) -> Cokgen:
    """i. köşeye oturan k×k kolon; dış hattın içinde kalan yönü seçer."""
    pts = dis.dis
    v = pts[i]
    n_once = _ic_normal(dis, (i - 1) % len(pts))
    n_sonra = _ic_normal(dis, i)
    for sx, sy in ((n_once[0] + n_sonra[0], n_once[1] + n_sonra[1]),
                   (-(n_once[0] + n_sonra[0]), -(n_once[1] + n_sonra[1]))):
        ex = 1.0 if sx > 1e-9 else (-1.0 if sx < -1e-9 else 0.0)
        ey = 1.0 if sy > 1e-9 else (-1.0 if sy < -1e-9 else 0.0)
        if ex == 0 or ey == 0:
            continue
        aday = _C((v.x, v.y), (v.x + ex * k, v.y), (v.x + ex * k, v.y + ey * k), (v.x, v.y + ey * k))
        if shapely_e(dis).buffer(0.1).covers(shapely_e(aday)):
            return aday
    raise ValueError(f"köşe {i} için içte kolon yerleşmedi")


def _acik_taban(dis: Cokgen, i: int, t: float, u_merkez: float, genislik: float) -> Cokgen:
    pts = dis.dis
    p, q = pts[i], pts[(i + 1) % len(pts)]
    dx, dy = q.x - p.x, q.y - p.y
    L = (dx * dx + dy * dy) ** 0.5
    tx, ty = dx / L, dy / L
    nx, ny = _ic_normal(dis, i)
    u0, u1 = u_merkez - genislik / 2, u_merkez + genislik / 2
    return _C((p.x + tx * u0, p.y + ty * u0), (p.x + tx * u1, p.y + ty * u1),
              (p.x + tx * u1 + nx * t, p.y + ty * u1 + ny * t), (p.x + tx * u0 + nx * t, p.y + ty * u0 + ny * t))


def _kenar_uzunluk(dis: Cokgen, i: int) -> float:
    pts = dis.dis
    p, q = pts[i], pts[(i + 1) % len(pts)]
    return ((q.x - p.x) ** 2 + (q.y - p.y) ** 2) ** 0.5


def _mahaller(dis: Cokgen, p: Parametre, kat_i: int) -> list[Mahal]:
    """İç hat (dış hat − duvar kalınlığı) x ekseninde eşit şeritlere bölünür; adlar SALON, ODA 1, ODA 2…"""
    if p.mahal_sayisi <= 0:
        return []
    ic = ofset(dis, -p.duvar_kalinlik)
    xs = [q.x for q in ic.dis]
    x0, x1 = min(xs), max(xs)
    adlar = ["SALON"] + [f"ODA {j}" for j in range(1, 50)]
    out = []
    for j in range(p.mahal_sayisi):
        a = x0 + (x1 - x0) * j / p.mahal_sayisi
        b = x0 + (x1 - x0) * (j + 1) / p.mahal_sayisi
        serit = _C((a, -1e7), (b, -1e7), (b, 1e7), (a, 1e7))
        parca = shapely_e(ic).intersection(shapely_e(serit))
        if parca.is_empty:
            continue
        if isinstance(parca, MultiPolygon):
            parca = max(parca.geoms, key=lambda g: g.area)
        out.append(Mahal(id=f"kat{kat_i}-mahal-{j}", ad=adlar[j], sinir=shapely_den(parca), meta=META))
    return out


MERDIVEN_PAY_MM = (600.0, 300.0)   # flight start from the inner face of the first room: along x, along y


def _merdiven(dis: Cokgen, p: Parametre, kat_i: int, kot: float) -> list[Merdiven]:
    """One straight flight (G1) in the first room, rising along +x to the storey above. The riser lines are the
    truth: riser j at x0 + j * going, from y0 to y0 + width; riser height = storey height / riser count."""
    if p.merdiven is None or kat_i >= p.kat_sayisi - 1:
        return []
    n, going, en = p.merdiven
    ic = ofset(dis, -p.duvar_kalinlik)
    x0 = min(q.x for q in ic.dis) + MERDIVEN_PAY_MM[0]
    y0 = min(q.y for q in ic.dis) + MERDIVEN_PAY_MM[1]
    rihtlar = [Riht(a=Nokta2(x=x0 + j * going, y=y0), b=Nokta2(x=x0 + j * going, y=y0 + en)) for j in range(n)]
    kova = _C((x0, y0), (x0 + (n - 1) * going, y0), (x0 + (n - 1) * going, y0 + en), (x0, y0 + en))
    if not shapely_e(ic).contains(shapely_e(kova)):
        raise ValueError("merdiven ilk mahale sığmıyor")
    return [Merdiven(id=f"kat{kat_i}-merdiven-0", meta=META, prizma=Prizma(taban=kova, z0=kot, yukseklik=p.kat_yukseklik),
                     rihtlar=rihtlar, riht_yukseklik=p.kat_yukseklik / n)]


def uret(p: Parametre, ad: str = "SENTETIK") -> Bina:
    taban0 = dis_hat(p)
    katlar = []
    for i in range(p.kat_sayisi):
        kot = i * p.kat_yukseklik
        dis = taban0 if (i == 0 or p.kademe <= 0) else ofset(taban0, -p.kademe)
        n = len(dis.dis)
        duvarlar = [Duvar(id=f"kat{i}-duvar-{j}", kalinlik=p.duvar_kalinlik, meta=META,
                          prizma=Prizma(taban=_duvar_taban(dis, j, p.duvar_kalinlik), z0=kot, yukseklik=p.kat_yukseklik))
                    for j in range(n)]
        kolonlar = [Kolon(id=f"kat{i}-kolon-{j}", meta=META,
                          prizma=Prizma(taban=_kolon_taban(dis, j, p.kolon), z0=kot, yukseklik=p.kat_yukseklik))
                    for j in range(n)]
        bosluklar = []
        if i == 0:
            g, h = p.kapi
            bosluklar.append(Bosluk(id="kat0-kapi-0", tur="kapi", duvar_id="kat0-duvar-0", meta=META,
                                    prizma=Prizma(taban=_acik_taban(dis, 0, p.duvar_kalinlik, 1500.0, g), z0=kot, yukseklik=h)))
        g, h, denizlik = p.pencere
        for j in range(n):
            if _kenar_uzunluk(dis, j) >= 3000.0:
                bosluklar.append(Bosluk(id=f"kat{i}-pencere-{j}", tur="pencere", duvar_id=f"kat{i}-duvar-{j}", meta=META,
                                        prizma=Prizma(taban=_acik_taban(dis, j, p.duvar_kalinlik, _kenar_uzunluk(dis, j) / 2, g),
                                                      z0=kot + denizlik, yukseklik=h)))
        katlar.append(Kat(no=i, ad="ZEMİN KAT" if i == 0 else f"{i}. KAT", kot=kot, yukseklik=p.kat_yukseklik,
                          dis_hat=dis, duvarlar=duvarlar, kolonlar=kolonlar, bosluklar=bosluklar,
                          mahaller=_mahaller(dis, p, i), merdivenler=_merdiven(dis, p, i, kot), meta=META))
    return Bina(ad=ad, katlar=katlar, meta=META)
