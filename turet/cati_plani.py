"""Çatı planı — MODELDEN (Bina v3 `Cati.yuzeyler`), DXF okunmaz.

Kenar türleri yüzeylerden türetilir (iskelet bilgisi modelde tutulmaz; üretim yalnız IR'den):
  iki yüzeyin paylaştığı kenar → iç kenar: iki ucu da saçak kotunun üstünde ve eşit → MAHYA; bir ucu saçak çokgeninin
  köşesinde → o köşe dışbükeyse KALÇA, içbükeyse DERE; tek yüzeyin kenarı → SAÇAK (oluk çokgeni çizer).
Eğim oku: yüzey düzlem normalinin yatay bileşeni (aşağı yön), ağırlık merkezinden.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from shapely.geometry import Polygon
from shapely.ops import unary_union

from bina.birim import HASSASIYET_MM, yuvarla
from bina.geometri.prizma import Hat
from bina.sema import Bina, CatiYuzeyi
from turet.dxf_cikti import Cizim
from turet.stil import katman


@dataclass
class PlanOge:
    katman: str
    noktalar: tuple          # ((x, y), ...)
    kapali: bool
    kimlik: str


def _anahtar(p, q):
    a = (yuvarla(p.x), yuvarla(p.y), yuvarla(p.z))
    b = (yuvarla(q.x), yuvarla(q.y), yuvarla(q.z))
    return (a, b) if a <= b else (b, a)


def _egik(y: CatiYuzeyi) -> bool:
    zs = [k.z for k in y.koseler]
    return max(zs) - min(zs) > HASSASIYET_MM


def _asagi_yon(y: CatiYuzeyi):
    """Düzlem normalinin (yukarı bakan) yatay bileşeni = aşağı eğim yönü."""
    p = np.array([[k.x, k.y, k.z] for k in y.koseler], dtype=float)
    orta = p.mean(axis=0)
    _, _, vt = np.linalg.svd(p - orta)
    n = vt[2]
    if n[2] < 0:
        n = -n
    L = math.hypot(n[0], n[1])
    if L == 0:
        return None
    return (n[0] / L, n[1] / L)


def cati_plani_ogeleri(bina: Bina, stil: dict, hatlar: dict[str, Hat] | None = None) -> tuple[list[PlanOge], dict]:
    bilgi: dict[str, Any] = {"mahya": 0, "kalca": 0, "dere": 0, "sacak": 0, "teras": 0, "ok": 0, "yazilar": [], "notlar": [],
             "mahya_kotu": None, "sacak_kotu": None}
    ogeler: list[PlanOge] = []
    if not bina.cati or not bina.cati.yuzeyler:
        bilgi["notlar"].append("çatı yok (modelde Cati boş)")
        return ogeler, bilgi
    egik = [y for y in bina.cati.yuzeyler if _egik(y)]
    teras = [y for y in bina.cati.yuzeyler if not _egik(y)]
    sacak_z = min(k.z for y in egik for k in y.koseler) if egik else None
    mahya_z = max(k.z for y in egik for k in y.koseler) if egik else None
    bilgi["sacak_kotu"], bilgi["mahya_kotu"] = sacak_z, mahya_z
    sayim: dict = {}
    for y in egik:
        n = len(y.koseler)
        for i in range(n):
            k = _anahtar(y.koseler[i], y.koseler[(i + 1) % n])
            sayim[k] = sayim.get(k, 0) + 1
    # saçak çokgeni = eğik yüzeylerin birleşimi; köşe dışbükeyliği (CCW halkada sol dönüş = dışbükey)
    halkalar = []
    if egik:
        birl = unary_union([Polygon([(k.x, k.y) for k in y.koseler]) for y in egik])
        parcalar = [birl] if birl.geom_type == "Polygon" else [g for g in birl.geoms if g.geom_type == "Polygon"]
        for pz in parcalar:
            pts = list(pz.exterior.coords)[:-1]
            if not pz.exterior.is_ccw:
                pts = pts[::-1]
            halkalar.append(pts)
            ogeler.append(PlanOge("oluk", tuple((round(x, 1), round(z, 1)) for x, z in pts), True, "oluk"))
    konveks: dict[tuple, bool] = {}
    for pts in halkalar:
        n = len(pts)
        for i in range(n):
            a, b, c = pts[i - 1], pts[i], pts[(i + 1) % n]
            cr = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
            konveks[(yuvarla(b[0]), yuvarla(b[1]))] = cr > 0
    for (a, b), adet in sayim.items():
        assert sacak_z is not None   # sayim is filled from sloped planes only, and sacak_z is set whenever there are any
        if adet < 2:
            bilgi["sacak"] += 1
            continue
        za, zb = a[2], b[2]
        boy = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
        # mahya: iki ucu da saçak üstünde ve NEREDEYSE yatay (gerçek binada karşı duvarlar 0,1–0,6° çarpık → uçlar birkaç mm farklı)
        if min(za, zb) > sacak_z + HASSASIYET_MM and abs(za - zb) / boy <= float(stil["cati_plani"]["mahya_egim_orani"]):
            tur = "mahya"
        else:
            alt = a if za < zb else b
            kose = (alt[0], alt[1])
            if abs(alt[2] - sacak_z) <= HASSASIYET_MM and kose in konveks:
                tur = "kalca" if konveks[kose] else "dere"
            else:
                tur = "kalca"   # iç olay noktasından yükselen ara kenar (kanat–gövde geçişi)
        ogeler.append(PlanOge("dere" if tur == "dere" else "cati", ((a[0], a[1]), (b[0], b[1])), False, tur))
        bilgi[tur] += 1
    for y in teras:
        ogeler.append(PlanOge("teras", tuple((k.x, k.y) for k in y.koseler), True, y.id))
        bilgi["teras"] += 1
    # eğim okları
    boy = float(stil["cati_plani"]["ok_boy_mm"])
    bas = float(stil["cati_plani"]["ok_bas_mm"])
    egim = bina.cati.egim_yuzde
    for y in egik:
        d = _asagi_yon(y)
        if d is None:
            continue
        c = Polygon([(k.x, k.y) for k in y.koseler]).centroid
        x0, y0 = c.x - d[0] * boy / 2, c.y - d[1] * boy / 2
        x1, y1 = c.x + d[0] * boy / 2, c.y + d[1] * boy / 2
        ogeler.append(PlanOge("ok", ((round(x0, 1), round(y0, 1)), (round(x1, 1), round(y1, 1))), False, f"ok-{y.id}"))
        px, py = -d[1], d[0]
        for s in (1, -1):
            ogeler.append(PlanOge("ok", ((round(x1, 1), round(y1, 1)),
                                         (round(x1 - d[0] * bas + px * bas / 2 * s, 1), round(y1 - d[1] * bas + py * bas / 2 * s, 1))),
                                  False, f"okbas-{y.id}"))
        bilgi["ok"] += 1
        if egim is not None:
            bilgi["yazilar"].append((stil["cati_plani"]["egim_yazi"].format(egim=egim), round(c.x + px * bas, 1), round(c.y + py * bas, 1), "yazi"))
    # kotlar
    if mahya_z is not None:
        m = next((o for o in ogeler if o.kimlik == "mahya"), None)
        if m is not None:
            mx = (m.noktalar[0][0] + m.noktalar[1][0]) / 2
            my = (m.noktalar[0][1] + m.noktalar[1][1]) / 2
            bilgi["yazilar"].append((f"+{mahya_z / 1000.0:.2f} (mahya)", round(mx, 1), round(my, 1), "kot"))
        if halkalar:
            assert sacak_z is not None   # halkalar too
            bilgi["yazilar"].append((f"+{sacak_z / 1000.0:.2f} (saçak)", round(halkalar[0][0][0], 1), round(halkalar[0][0][1], 1), "kot"))
    # en üst kat dış hattı
    if bina.katlar:
        ust = max(bina.katlar, key=lambda k: k.no)
        ogeler.append(PlanOge("dis_hat", tuple((p.x, p.y) for p in ust.dis_hat.dis), True, f"kat{ust.no}-dis-hat"))
    # kesit hatları: saçak çokgenini taşmayla geçen çizgi + iki uçta harf
    if hatlar and halkalar:
        tasma = float(stil["cati_plani"]["kesit_hat_tasma_mm"])
        for harf, hat in hatlar.items():
            tx, ty = hat.b.x - hat.a.x, hat.b.y - hat.a.y
            L = math.hypot(tx, ty) or 1.0
            tx, ty = tx / L, ty / L
            us = [(x - hat.a.x) * tx + (y - hat.a.y) * ty for pts in halkalar for x, y in pts]
            u0, u1 = min(us) - tasma, max(us) + tasma
            p0 = (round(hat.a.x + tx * u0, 1), round(hat.a.y + ty * u0, 1))
            p1 = (round(hat.a.x + tx * u1, 1), round(hat.a.y + ty * u1, 1))
            ogeler.append(PlanOge("kesit_hat", (p0, p1), False, f"kesit-{harf}"))
            bilgi["yazilar"].append((harf, p0[0], p0[1], "kesit_harf"))
            bilgi["yazilar"].append((harf, p1[0], p1[1], "kesit_harf"))
    return ogeler, bilgi


def cati_plani_dxf(bina: Bina, stil: dict, yol: Path, hatlar: dict[str, Hat] | None = None, notlar_ek: list[str] | None = None) -> dict:
    ogeler, bilgi = cati_plani_ogeleri(bina, stil, hatlar)
    c = Cizim(stil.get("birim", "cm"))
    g = stil["cati_plani"]
    for anahtar in ("dis_hat", "oluk", "cati", "dere", "teras", "ok", "kesit_hat", "kot", "yazi"):
        ad, lw, renk = katman(stil, "cati_plani", anahtar)
        c.katman(ad, lw, renk)
    for o in ogeler:
        ad, lw, _ = katman(stil, "cati_plani", o.katman)
        if o.kapali:
            c.cokgen(list(o.noktalar), ad, kapali=True, lw=lw if o.katman == "teras" else None)
        else:
            (x0, y0), (x1, y1) = o.noktalar
            c.cizgi(x0, y0, x1, y1, ad)
    for metin, x, y, tur in bilgi["yazilar"]:
        if tur == "kot":
            c.yazi(metin, x, y, float(g["kot_yazi_h_mm"]), katman(stil, "cati_plani", "kot")[0])
        elif tur == "kesit_harf":
            c.yazi(metin, x, y, float(g["kesit_harf_h_mm"]), katman(stil, "cati_plani", "kesit_hat")[0])
        else:
            c.yazi(metin, x, y, float(g["kot_yazi_h_mm"]), katman(stil, "cati_plani", "yazi")[0])
    if bina.katlar:
        ys = [p.y for k in bina.katlar for p in k.dis_hat.dis]
        xs = [p.x for k in bina.katlar for p in k.dis_hat.dis]
        c.yazi(g["baslik"], min(xs), max(ys) + 2500.0, float(g["baslik_h_mm"]), katman(stil, "cati_plani", "yazi")[0])
    c.kaydet(yol)
    bilgi["sayim"] = dict(c.sayim)
    notlar = ["ÇATI PLANI — modelden (Bina v3 Cati.yuzeyler), DXF okunmadı",
              f"mahya {bilgi['mahya']} · kalça {bilgi['kalca']} · dere {bilgi['dere']} · saçak kenarı {bilgi['sacak']} · teras {bilgi['teras']} · eğim oku {bilgi['ok']}",
              f"mahya kotu {(bilgi['mahya_kotu'] or 0) / 1000.0:.2f} m · saçak kotu {(bilgi['sacak_kotu'] or 0) / 1000.0:.2f} m (= en üst kat tavanı)",
              "mertek ızgarası, baca deliği, iniş borusu, aks balonları, ölçülendirme: bu sürümün kapsamı dışı (bilerek)"]
    notlar += bilgi["notlar"] + (notlar_ek or [])
    Path(yol).with_suffix(".NOTLAR.txt").write_text("\n".join(notlar), encoding="utf-8")
    return bilgi
