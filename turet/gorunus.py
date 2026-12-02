"""Görünüş = modelin düşey düzleme izdüşümü. DXF OKUMAZ.

(u, z): u görünüş hattı boyunca, z kot. Kütle: kat siluetleri (duvar izdüşümlerinin birleşimi) × kat yüksekliği;
derinliğe göre kalem (kutle / arkada / uzak). Doğrama: kendisini örten daha önde duvar yoksa çizilir.
Çatı silueti modelden.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from shapely.geometry import GeometryCollection, MultiPolygon, Polygon, box
from shapely.ops import unary_union

from bina.birim import HASSASIYET_MM
from bina.geometri.prizma import Hat, izdusum
from bina.sema import Bina, Nokta2
from turet.dxf_cikti import Cizim
from turet.olcu import ciz as olcu_ciz
from turet.olcu import olculer
from turet.stil import katman

YONLER = ("on", "arka", "sag", "sol")
ADLAR = {"on": "ÖN", "arka": "ARKA", "sag": "SAĞ", "sol": "SOL"}


@dataclass(frozen=True)
class GorunusOge:
    katman: str
    cokgen: tuple[tuple[float, float], ...]
    kapali: bool
    kat_no: int
    eleman_id: str
    derinlik_mm: float


def bina_zarf(bina: Bina) -> tuple[float, float, float, float]:
    xs = [p.x for k in bina.katlar for p in k.dis_hat.dis]
    ys = [p.y for k in bina.katlar for p in k.dis_hat.dis]
    return min(xs), min(ys), max(xs), max(ys)


def bina_acisi(bina: Bina) -> float:
    """Binanın baskın duvar açısı (derece, (−45, 45]); uzunlukla ağırlıklı dairesel ortalama (mod 90).
    Taslaklar çizimde hafif dönük olabiliyor (ÖLÇÜLDÜ: 0,4–0,6° dönüklükte eksene paralel izdüşüm 12 m'de 90 mm kaydırıyordu).
    Görünüş binanın KENDİ eksenine paralel alınır."""
    import math
    sx = sy = 0.0
    for kat in bina.katlar:
        for d in kat.duvarlar:
            ps = (d.kaba_prizma or d.prizma).taban.dis
            e1 = (ps[1].x - ps[0].x, ps[1].y - ps[0].y)
            e2 = (ps[2].x - ps[1].x, ps[2].y - ps[1].y)
            uz = e1 if math.hypot(*e1) >= math.hypot(*e2) else e2
            L = math.hypot(*uz)
            if L <= 0:
                continue
            a4 = 4.0 * math.atan2(uz[1], uz[0])  # mod 90° için 4×
            sx += L * math.cos(a4)
            sy += L * math.sin(a4)
    if sx == 0 and sy == 0:
        return 0.0
    return math.degrees(math.atan2(sy, sx) / 4.0)


def gorunus_hat(bina: Bina, yon: str, pay: float = 1000.0) -> Hat:
    """Bakış içeri; hat binanın baskın eksenine paralel. on: −n tarafı (yerel y küçük), arka, sag (+t), sol (−t)."""
    import math
    r = math.radians(bina_acisi(bina))
    tx, ty = math.cos(r), math.sin(r)
    nx, ny = -ty, tx
    pts = [(p.x, p.y) for k in bina.katlar for p in k.dis_hat.dis]
    us = [x * tx + y * ty for x, y in pts]
    vs = [x * nx + y * ny for x, y in pts]
    u0, u1, v0, v1 = min(us), max(us), min(vs), max(vs)

    def P(u, v):
        return Nokta2(x=u * tx + v * nx, y=u * ty + v * ny)
    if yon == "on":
        return Hat(a=P(u0, v0 - pay), b=P(u1, v0 - pay))
    if yon == "arka":
        return Hat(a=P(u1, v1 + pay), b=P(u0, v1 + pay))
    if yon == "sag":
        return Hat(a=P(u1 + pay, v0), b=P(u1 + pay, v1))
    if yon == "sol":
        return Hat(a=P(u0 - pay, v1), b=P(u0 - pay, v0))
    raise ValueError(yon)


def _parcalar(geom) -> list[Polygon]:
    if geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [geom]
    if isinstance(geom, (MultiPolygon, GeometryCollection)):
        out = []
        for g in geom.geoms:
            out.extend(_parcalar(g))
        return out
    return []


def _kose(p: Polygon) -> tuple[tuple[float, float], ...]:
    return tuple((round(x, 1), round(z, 1)) for x, z in list(p.exterior.coords)[:-1])


def _derinlik(hat: Hat, taban) -> float:
    return min(abs(hat.taraf(p)) for p in taban.dis)


def gorunus_ogeleri(bina: Bina, yon: str, stil: dict) -> tuple[list[GorunusOge], dict]:
    hat = gorunus_hat(bina, yon)
    ince = float(stil["gorunus"]["derinlik_ince_mm"])
    uzak = float(stil["gorunus"]["uzak_mm"])
    ortulme_orani = float(stil["gorunus"]["ortulme_orani"])
    kenar_orani = float(stil["gorunus"]["kenar_gorunum_orani"])
    alan_eps = HASSASIYET_MM * HASSASIYET_MM
    ogeler: list[GorunusOge] = []
    bilgi: dict[str, Any] = {"yon": yon, "notlar": [], "kutle": 0, "arkada": 0, "dograma": 0, "dograma_arkada": 0,
             "dograma_ortulu": 0, "yazilar": []}
    # Duvar izdüşümleri (kat, u0, u1, derinlik, kutu)
    duvar_kutulari = []  # (derinlik, poly(u,z), kat_no, id)
    en_alt = min(k.no for k in bina.katlar)
    for kat in bina.katlar:
        for d in kat.duvarlar:  # kütle yalnız DUVARLARDAN (kolon duvara gömülü; ölçüldü: kolon prizması çapayı 49 mm şişiriyordu)
            prz = getattr(d, "kaba_prizma", None) or d.prizma   # KABA yüz (bina hattı; denetim çapası)
            iz = izdusum(prz, hat)
            if iz is None or iz.u1 - iz.u0 <= 0:
                continue
            z0 = min(iz.z0, 0.0) if kat.no == en_alt else iz.z0  # en alt kat duvarı ±0.00'a iner (subasman)
            duvar_kutulari.append((_derinlik(hat, prz.taban), box(iz.u0, z0, iz.u1, iz.z1), kat.no, d.id))
    if not duvar_kutulari:
        bilgi["notlar"].append("duvar yok")
        return [], bilgi
    on_derinlik = min(t[0] for t in duvar_kutulari)
    # SİLUET = bütün duvarların (tüm katlar) izdüşüm birleşiminin dış halkası → kutle (ön kalem). Kademe: derinlik
    # basamakları siluetin içinde arkada/uzak kalemle (önde/arkada kalem kalınlığıyla ayrılır).
    tum_birlesim = unary_union([t[1] for t in duvar_kutulari])
    for q in _parcalar(tum_birlesim):
        ogeler.append(GorunusOge("kutle", _kose(Polygon(q.exterior.coords)), True, -99, "siluet", round(on_derinlik, 1)))
        bilgi["kutle"] += 1
    onde = [t for t in duvar_kutulari if t[0] <= on_derinlik + ince]
    ortucu = unary_union([t[1] for t in onde])
    for derinlik, poly, kat_no, oid in sorted((t for t in duvar_kutulari if t[0] > on_derinlik + ince), key=lambda t: t[0]):
        gorunur = poly.difference(ortucu)
        for q in _parcalar(gorunur):
            if q.area < alan_eps:
                continue
            ogeler.append(GorunusOge("kutle_uzak" if derinlik - on_derinlik > uzak else "kutle_arkada", _kose(q), True, kat_no, oid, round(derinlik, 1)))
            bilgi["arkada"] += 1
        ortucu = unary_union([ortucu, poly])
    # Doğramalar
    duvar_idx = {d.id: d for kat in bina.katlar for d in kat.duvarlar}
    for kat in bina.katlar:
        for b in kat.bosluklar:
            iz = izdusum(b.prizma, hat)
            if iz is None:
                continue
            import math
            ps = b.prizma.taban.dis
            e1 = (ps[1].x - ps[0].x, ps[1].y - ps[0].y)
            e2 = (ps[2].x - ps[1].x, ps[2].y - ps[1].y)
            uz = e1 if math.hypot(*e1) >= math.hypot(*e2) else e2
            gen = math.hypot(*uz)
            htx, hty = hat._birim()
            cos_t = abs(uz[0] * htx + uz[1] * hty) / (gen or 1.0)
            if gen * cos_t < kenar_orani * gen:
                continue  # hatta dik duvar: kenar görünür, doğrama görünmez
            dv = duvar_idx.get(b.duvar_id)
            derinlik = _derinlik(hat, (dv or b).prizma.taban)
            # Doğrama GERÇEK genişliğiyle (duvar ekseni boyunca), merkezden; bbox izdüşümü derinliği de katıyordu (ÖLÇÜLDÜ: +2 mm, 0,56°)
            cu = sum(p.x for p in ps) / 4.0
            cv = sum(p.y for p in ps) / 4.0
            um = hat.u(Nokta2(x=cu, y=cv))
            yarim = gen * cos_t / 2.0
            rect = box(um - yarim, iz.z0, um + yarim, iz.z1)
            ortenler = [t[1] for t in duvar_kutulari if t[0] < derinlik - HASSASIYET_MM and t[3] != b.duvar_id]
            if ortenler and unary_union(ortenler).intersection(rect).area > ortulme_orani * rect.area:
                bilgi["dograma_ortulu"] += 1
                continue
            if derinlik <= on_derinlik + ince:
                ogeler.append(GorunusOge("dograma", _kose(rect), True, kat.no, b.id, round(derinlik, 1)))
                bilgi["dograma"] += 1
            else:
                ogeler.append(GorunusOge("uzak" if derinlik - on_derinlik > uzak else "arkada", _kose(rect), True, kat.no, b.id, round(derinlik, 1)))
                bilgi["dograma_arkada"] += 1
    # Çatı silueti: yüzey izdüşümlerinin birleşiminin dış halkası (Çatııı); saçak kotunda oluk çizgisi (OLUK)
    bilgi["cati"] = 0
    mahya_kotu = None
    if bina.cati and bina.cati.yuzeyler:
        from bina.geometri.yuzey import izdusum_yuzey
        polys = []
        for y in bina.cati.yuzeyler:
            pts = izdusum_yuzey(y, hat)
            try:
                p = Polygon(pts)
                if p.is_valid and p.area > alan_eps:
                    polys.append(p)
            except Exception:
                pass
            mz = max(k.z for k in y.koseler)
            mahya_kotu = mz if mahya_kotu is None else max(mahya_kotu, mz)
        if polys:
            birl = unary_union(polys)
            for q in _parcalar(birl):
                ogeler.append(GorunusOge("cati", _kose(Polygon(q.exterior.coords)), True, -1, "cati", 0.0))
                bilgi["cati"] += 1
            sacak_z = min(k.z for y in bina.cati.yuzeyler for k in y.koseler)
            b0, _, b1, _ = birl.bounds
            ogeler.append(GorunusOge("oluk", ((round(b0, 1), round(sacak_z, 1)), (round(b1, 1), round(sacak_z, 1))), False, -1, "oluk", 0.0))
        bilgi["mahya_kotu"] = mahya_kotu
    # Kot yazıları + zemin çizgisi
    kx = float(stil["gorunus"]["kot_yazi_x_mm"])
    kh = float(stil["gorunus"]["kot_yazi_h_mm"])
    kotlar = {0.0}
    for kat in bina.katlar:
        kotlar.add(kat.kot)
        kotlar.add(kat.kot + kat.yukseklik)
    for z in sorted(kotlar):
        metin = "±0.00" if abs(z) < HASSASIYET_MM else f"{'+' if z > 0 else '-'}{abs(z) / 1000.0:.2f}"
        bilgi["yazilar"].append((metin, kx, z, kh, "kot"))
    if mahya_kotu is not None:
        bilgi["yazilar"].append((f"+{mahya_kotu / 1000.0:.2f} (mahya)", kx, mahya_kotu, kh, "kot"))
    u_min = min(t[1].bounds[0] for t in duvar_kutulari)
    u_max = max(t[1].bounds[2] for t in duvar_kutulari)
    bilgi["zemin_cizgisi"] = (u_min - 1000.0, 0.0, u_max + 1000.0, 0.0)
    bilgi["hat"] = hat
    return ogeler, bilgi


def gorunus_dxf(bina: Bina, yon: str, stil: dict, yol: Path, notlar_ek: list[str] | None = None) -> dict:
    ogeler, bilgi = gorunus_ogeleri(bina, yon, stil)
    c = Cizim(stil.get("birim", "cm"))
    for anahtar in ("kutle", "dograma", "arkada", "uzak", "cati", "oluk", "kot", "tabii_zemin", "yazi"):
        ad, lw, renk = katman(stil, "gorunus", anahtar)
        c.katman(ad, lw, renk)
    ust = max((kat.kot + kat.yukseklik for kat in bina.katlar), default=0.0)
    ust = max(ust, bilgi.get("mahya_kotu") or 0.0)
    for o in ogeler:
        ad, lw, _ = katman(stil, "gorunus", o.katman)
        if o.katman in ("kutle_arkada", "kutle_uzak"):
            c.cokgen(list(o.cokgen), ad, kapali=True, lw=lw)  # aynı katman, nesne kalemi ince
            continue
        if o.katman == "kutle":
            # denetim çapası: dış kenarlar DÜŞEY LINE olarak da yazılır (en uzun düşey çizgiler)
            c.cokgen(list(o.cokgen), ad, kapali=True)
            pts = list(o.cokgen)
            for (u0, z0), (u1, z1) in zip(pts, pts[1:] + pts[:1]):
                if abs(u0 - u1) < HASSASIYET_MM and abs(z1 - z0) > 0:
                    c.cizgi(u0, z0, u1, z1, ad)
        else:
            c.cokgen(list(o.cokgen), ad, kapali=o.kapali)
    for metin, u, z, h, k in bilgi["yazilar"]:
        c.yazi(metin, u, z, h, katman(stil, "gorunus", k)[0])
    u0, z0, u1, z1 = bilgi["zemin_cizgisi"]
    c.cizgi(u0, z0, u1, z1, katman(stil, "gorunus", "tabii_zemin")[0])
    # G2: dimensions on drawn geometry only (re-measured by dogrula/olcu_denetim.py)
    yapi = [o for o in ogeler if o.katman not in ("kot", "yazi")]
    olc = olculer(bina, [q for o in yapi for q in o.cokgen],
                  [q for o in ogeler if o.katman == "kutle" for q in o.cokgen], stil["gorunus"], bilgi.get("mahya_kotu"))
    ad_olcu, lw_o, renk_o = katman(stil, "gorunus", "olcu")
    c.katman(ad_olcu, lw_o, renk_o)
    olcu_ciz(c, olc, ad_olcu, float(stil["gorunus"]["olcu_yazi_h_mm"]))
    bilgi["olcu"] = len(olc)
    c.yazi(stil["gorunus"]["baslik"].format(ad=stil["gorunus"].get("adlar", ADLAR)[yon]), 0.0, ust + 1500.0, float(stil["gorunus"]["baslik_h_mm"]), katman(stil, "gorunus", "yazi")[0])
    c.kaydet(yol)
    bilgi["sayim"] = dict(c.sayim)
    notlar = [f"GÖRÜNÜŞ {ADLAR[yon]} — modelden (Bina v3), DXF okunmadı",
              f"kütle {bilgi['kutle']} · arkada {bilgi['arkada']} · doğrama ön {bilgi['dograma']} / geride {bilgi['dograma_arkada']} / örtülü {bilgi['dograma_ortulu']}"]
    notlar += bilgi["notlar"] + (notlar_ek or [])
    Path(yol).with_name(Path(yol).stem + ".NOTLAR.txt").write_text("\n".join(notlar) + "\n", encoding="utf-8")
    bilgi.pop("hat", None)
    return bilgi
