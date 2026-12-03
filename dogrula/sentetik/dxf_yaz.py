"""Sentetik Bina → taslak DXF (yalnız YAZAR; okumaz)."""
from __future__ import annotations

import math
from pathlib import Path

import ezdxf

from bina.geometri.cokgen import shapely_e
from bina.sema import Bina, Cokgen, Nokta2

KATMANLAR_VARSAYILAN: dict[str, str] = {"duvar": "DUVAR", "kolon": "KOLON", "kapi": "KAPI",
                                        "pencere": "PENCERE", "yazi": "YAZI", "cerceve": "CERCEVE",
                                        "mahal": "MAHAL", "merdiven": "MERDIVEN"}  # mahal adı MAHAL katmanında (plan_bolgeleri)


def _noktalar(c: Cokgen, dx: float, olcek: float):
    return [((p.x + dx) * olcek, p.y * olcek) for p in c.dis]


def dxf_yaz(bina: Bina, yol: Path, katmanlar: dict[str, str] = KATMANLAR_VARSAYILAN,
            birim_metre: float = 100.0, kat_arasi_bosluk_mm: float = 10000.0, burun_mm: float = 0.0) -> dict[str, int]:
    """Katlar x ekseninde yan yana; her katın üstünde başlık TEXT'i, çevresinde çerçeve.
    birim_metre = 1 m kaç DXF birimi (100 → cm). burun_mm > 0: her rıhtın bu kadar aşağısında basamak burnu çizgisi
    (taslaklardaki çift çizgi); rıhtın kendisi yerinde kalır."""
    olcek = birim_metre / 1000.0  # mm → DXF birimi
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = {1000.0: 4, 100.0: 5, 1.0: 6}.get(birim_metre, 0)  # mm / cm / m
    for ad in katmanlar.values():
        if ad not in doc.layers:
            doc.layers.add(ad)
    msp = doc.modelspace()
    sayim: dict[str, int] = {ad: 0 for ad in katmanlar.values()}

    def ekle(cokgen: Cokgen, katman: str, dx: float):
        msp.add_lwpolyline(_noktalar(cokgen, dx, olcek), close=True, dxfattribs={"layer": katman})
        sayim[katman] += 1

    def yazi(metin: str, x: float, y: float, h_mm: float = 500.0, katman: str | None = None):
        kat_adi = katman or katmanlar["yazi"]
        msp.add_text(metin, dxfattribs={"layer": kat_adi, "height": h_mm * olcek}).set_placement((x * olcek, y * olcek))
        sayim[kat_adi] = sayim.get(kat_adi, 0) + 1

    dx = 0.0
    for kat in bina.katlar:
        xs = [p.x for p in kat.dis_hat.dis]
        ys = [p.y for p in kat.dis_hat.dis]
        en = max(xs) - min(xs)
        for d in kat.duvarlar:
            ekle(d.prizma.taban, katmanlar["duvar"], dx)
        for k in kat.kolonlar:
            ekle(k.prizma.taban, katmanlar["kolon"], dx)
        kapi_no = pencere_no = 0
        for b in kat.bosluklar:
            ekle(b.prizma.taban, katmanlar[b.tur], dx)
            c = b.prizma.taban.dis
            cx = sum(p.x for p in c) / len(c)
            cy = sum(p.y for p in c) / len(c)
            g = max(((c[0].x - c[1].x) ** 2 + (c[0].y - c[1].y) ** 2) ** 0.5,
                    ((c[1].x - c[2].x) ** 2 + (c[1].y - c[2].y) ** 2) ** 0.5)
            if b.tur == "kapi":
                kapi_no += 1
                yazi(f"K{kapi_no} {g / 10:.0f}/{b.prizma.yukseklik / 10:.0f}", cx + dx, cy + 600.0, 250.0)
            else:
                pencere_no += 1
                yazi(f"P{pencere_no} {g / 10:.0f}/{b.prizma.yukseklik / 10:.0f}", cx + dx, cy + 600.0, 250.0)
        for m in kat.mahaller:
            c = shapely_e(m.sinir).centroid
            mk = katmanlar.get("mahal", katmanlar["yazi"])
            yazi(m.ad or "", c.x + dx, c.y + 200.0, 350.0, katman=mk)
            yazi(f"{shapely_e(m.sinir).area / 1e6:.2f} m²", c.x + dx, c.y - 300.0, 250.0, katman=mk)
        for md in kat.merdivenler:
            # G1: riser lines as loose LINEs and the drafter's step numbers (1 = bottom step), as offices draw them
            mk = katmanlar.get("merdiven", katmanlar["yazi"])
            rs = md.rihtlar or []
            for j, r in enumerate(rs):
                msp.add_line(((r.a.x + dx) * olcek, r.a.y * olcek), ((r.b.x + dx) * olcek, r.b.y * olcek),
                             dxfattribs={"layer": mk})
                sayim[mk] = sayim.get(mk, 0) + 1
                nxt = rs[j + 1] if j + 1 < len(rs) else None
                g = ((nxt.a.x - r.a.x, nxt.a.y - r.a.y) if nxt else (r.a.x - rs[j - 1].a.x, r.a.y - rs[j - 1].a.y))
                if burun_mm > 0:
                    gl = math.hypot(*g)
                    ox, oy = -g[0] / gl * burun_mm, -g[1] / gl * burun_mm
                    msp.add_line(((r.a.x + ox + dx) * olcek, (r.a.y + oy) * olcek),
                                 ((r.b.x + ox + dx) * olcek, (r.b.y + oy) * olcek), dxfattribs={"layer": mk})
                    sayim[mk] += 1
                mx, my = (r.a.x + r.b.x) / 2 + g[0] / 2, (r.a.y + r.b.y) / 2 + g[1] / 2
                yazi(str(j + 1), mx + dx, my, 120.0, katman=mk)
        pay = 3000.0
        cerceve = Cokgen(dis=[Nokta2(x=min(xs) - pay, y=min(ys) - pay),
                              Nokta2(x=max(xs) + pay, y=min(ys) - pay),
                              Nokta2(x=max(xs) + pay, y=max(ys) + pay + 2000.0),
                              Nokta2(x=min(xs) - pay, y=max(ys) + pay + 2000.0)])
        ekle(cerceve, katmanlar["cerceve"], dx)
        yazi(f"{kat.ad} PLANI", min(xs) + dx, max(ys) + pay + 500.0, 700.0)
        dx += en + kat_arasi_bosluk_mm
    doc.saveas(str(yol))
    return sayim
