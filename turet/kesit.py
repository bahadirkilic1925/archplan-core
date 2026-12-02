"""Kesit = modelin düşey düzlemle kesiti. DXF OKUMAZ; yalnız Bina + Hat + stil.

(u, z) düzlemi: u hat boyunca yerel (0 = en soldaki kesilen duvar/kolon dış yüzü), z = kot (0 = ±0.00). mm.
Öğeler: kesilen duvar (boşluk çıkarılmış), kesilen kolon, kesilen pencere kasası, merdiven kovası, arkada görünen
(örtülme çıkarılmış; derinliğe göre arkada/uzak kalem). Çatı, döşeme, kiriş modelden.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from shapely.geometry import GeometryCollection, MultiPolygon, Polygon, box
from shapely.ops import unary_union

from bina.birim import HASSASIYET_MM
from bina.geometri.cokgen import shapely_e
from bina.geometri.prizma import Dikdortgen2, Hat, kesit_bina
from bina.sema import Bina, Cokgen, Nokta2
from turet.dxf_cikti import Cizim
from turet.olcu import ciz as olcu_ciz
from turet.olcu import olculer
from turet.stil import katman


@dataclass(frozen=True)
class KesitOge:
    katman: str                               # stil anahtarı (kesilen_duvar, kesilen_kolon, kesilen_pencere, merdiven, arkada, uzak)
    cokgen: tuple[tuple[float, float], ...]   # (u, z) mm
    kapali: bool
    kat_no: int
    eleman_id: str
    derinlik_mm: float


SLIVER_MM = 1.0   # an opening narrower than its wall by < 1 mm (drawing noise) must not leave a wall strip
COPLANAR_MM = 1.0   # beyond elements whose depths differ by less than this are in one plane
_ONCELIK = {"duvar": 0, "kolon": 0, "merdiven": 1, "kiris": 2, "doseme": 2}   # drawing order inside one plane


def _ac(geom):
    """Morphological opening: removes parts thinner than SLIVER_MM (e.g. the 0.1 mm strip left when a door is
    0.1 mm narrower than its wall, which would otherwise draw the wall as a full-height C shape). Mitre joins keep
    rectangles exact."""
    if geom.is_empty:
        return geom
    r = SLIVER_MM / 2.0
    return geom.buffer(-r, join_style=2).buffer(r, join_style=2)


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
    pts = list(p.exterior.coords)[:-1]
    return tuple((round(x, 1), round(z, 1)) for x, z in pts)


def _oge_indeksi(bina: Bina) -> dict:
    idx = {}
    for kat in bina.katlar:
        for grup in (kat.duvarlar, kat.kolonlar, kat.bosluklar, kat.merdivenler, kat.kirisler, kat.dosemeler):
            for o in grup:
                idx[o.id] = o
    return idx


def kesit_ogeleri(bina: Bina, hat: Hat, stil: dict) -> tuple[list[KesitOge], dict]:
    parcalar = kesit_bina(bina, hat)
    kesilen = [p for p in parcalar if p.kesilen]
    idx0 = _oge_indeksi(bina)
    # DUVAR = KABA gövde (plan kanalı sıva kabuğunu düşürür). Sıva ayrı katman.
    kaba_kesit: dict[str, list] = {}
    for p in kesilen:
        if p.tur == "duvar":
            o = idx0.get(p.eleman_id)
            if o is not None and getattr(o, "kaba_prizma", None) is not None:
                from bina.geometri.prizma import kesit as _kesit
                kaba_kesit[p.eleman_id] = _kesit(o.kaba_prizma, hat)
    bilgi: dict[str, Any] = {"notlar": [], "kesilen_duvar": 0, "kesilen_kolon": 0,
             "kesilen_bosluk": 0, "arkada": 0, "u_kaydirma_mm": 0.0, "yazilar": []}
    if not kesilen:
        bilgi["notlar"].append("hat hiçbir öğeyi kesmiyor")
        return [], bilgi
    yapisal = [p for p in kesilen if p.tur in ("duvar", "kolon")] or kesilen
    u_adaylar = []
    for p in yapisal:
        if p.tur == "duvar" and kaba_kesit.get(p.eleman_id):
            u_adaylar += [d.u0 for d in kaba_kesit[p.eleman_id]]
        else:
            u_adaylar.append(p.dik.u0)
    u0 = min(u_adaylar)
    bilgi["u_kaydirma_mm"] = round(u0, 1)
    idx = _oge_indeksi(bina)

    en_alt = min(k.no for k in bina.katlar)

    def sh(d: Dikdortgen2, kat_no: int | None = None) -> Polygon:
        z0 = d.z0
        if kat_no == en_alt and z0 > 0:
            z0 = 0.0  # en alt kat duvarı/kolonu ±0.00'a iner (subasman; temel bu sürümde yok)
        return box(d.u0 - u0, z0, d.u1 - u0, d.z1)

    ogeler: list[KesitOge] = []
    # Çizim geleneği: duvar PENCEREDEN geçerken de DUVAR olarak sürer, pencere kasası üstüne çizilir;
    # KAPI/AÇIKLIK ise duvarı gerçekten keser (lento üstünde duvar devam). Bu yüzden yalnız kapı/açıklık çıkarılır.
    bosluk_polys = []
    for p in kesilen:
        if p.tur == "bosluk":
            b = idx.get(p.eleman_id)
            if b is not None and b.tur in ("kapi", "aciklik"):
                bosluk_polys.append(sh(p.dik))
    bosluk_birlesim = unary_union(bosluk_polys) if bosluk_polys else None
    kasa = float(stil["kesit"]["pencere_kasa_mm"])
    uzak_mm = float(stil["kesit"]["uzak_mm"])

    for p in kesilen:
        if p.tur == "duvar":
            sivali = sh(p.dik, p.kat_no)
            kabalar = [sh(d, p.kat_no) for d in kaba_kesit.get(p.eleman_id, [])]
            kaba = unary_union(kabalar) if kabalar else sivali
            if bosluk_birlesim is not None:
                kaba = _ac(kaba.difference(bosluk_birlesim))
                sivali = _ac(sivali.difference(bosluk_birlesim))
            for q in _parcalar(kaba):
                ogeler.append(KesitOge("kesilen_duvar", _kose(q), True, p.kat_no, p.eleman_id, 0.0))
                bilgi["kesilen_duvar"] += 1
            if kabalar:
                for q in _parcalar(sivali.difference(unary_union(kabalar))):
                    if q.area >= HASSASIYET_MM * HASSASIYET_MM:
                        ogeler.append(KesitOge("siva", _kose(q), True, p.kat_no, p.eleman_id, 0.0))
        elif p.tur == "kolon":
            ogeler.append(KesitOge("kesilen_kolon", _kose(sh(p.dik, p.kat_no)), True, p.kat_no, p.eleman_id, 0.0))
            bilgi["kesilen_kolon"] += 1
        elif p.tur == "doseme":
            ogeler.append(KesitOge("doseme", _kose(sh(p.dik)), True, p.kat_no, p.eleman_id, 0.0))
        elif p.tur == "kiris":
            ogeler.append(KesitOge("kesilen_kiris", _kose(sh(p.dik)), True, p.kat_no, p.eleman_id, 0.0))
        elif p.tur == "merdiven":
            ogeler.append(KesitOge("merdiven", _kose(sh(p.dik)), False, p.kat_no, p.eleman_id, 0.0))
        elif p.tur == "bosluk":
            bilgi["kesilen_bosluk"] += 1
            b = idx.get(p.eleman_id)
            if b is not None and b.tur == "pencere":
                d = p.dik
                for ua, ub in ((d.u0 - u0, d.u0 - u0 + kasa), (d.u1 - u0 - kasa, d.u1 - u0)):
                    ogeler.append(KesitOge("kesilen_pencere", _kose(box(ua, d.z0, ub, d.z1)), True, p.kat_no, p.eleman_id, 0.0))
    # Arkada görünen: derinlik sırasıyla, öndekilerin örttüğü kısım çıkarılır
    gorunen = []
    for p in parcalar:
        if p.kesilen:
            continue
        o = idx.get(p.eleman_id)
        if o is None or p.tur == "bosluk":
            continue
        c = shapely_e(o.prizma.taban).centroid
        derinlik = abs(hat.taraf(Nokta2(x=c.x, y=c.y)))
        gorunen.append((derinlik, p))
    # Depth order with ties: elements within COPLANAR_MM of each other are one plane, and in that plane walls and
    # columns come first (a beam under a slab is in its wall's plane). Ordering by raw centroid depth let 0.05 mm of
    # drafting noise decide whether a beyond wall was drawn whole or cut in three by its own beam (found with V6).
    gorunen.sort(key=lambda t: t[0])
    planes: list[list] = []
    cur: list = []
    for t in gorunen:
        if cur and t[0] - cur[0][0] > COPLANAR_MM:
            planes.append(cur); cur = []
        cur.append(t)
    if cur:
        planes.append(cur)
    gorunen = [t for pl in planes for t in sorted(pl, key=lambda t: (_ONCELIK.get(t[1].tur, 9), t[0]))]
    ortucu = unary_union([sh(p.dik) for p in kesilen if p.tur in ("duvar", "kolon", "merdiven")]) if kesilen else None
    for derinlik, p in gorunen:
        poly = sh(p.dik)
        gorunur = _ac(poly.difference(ortucu)) if ortucu is not None else poly   # no strips thinner than SLIVER_MM
        for q in _parcalar(gorunur):
            if q.area < HASSASIYET_MM * HASSASIYET_MM:
                continue
            ogeler.append(KesitOge("uzak" if derinlik > uzak_mm else "arkada", _kose(q), False, p.kat_no, p.eleman_id, round(derinlik, 1)))
            bilgi["arkada"] += 1
        ortucu = poly if ortucu is None else unary_union([ortucu, poly])
    # Çatı: kesilen yüzeyler → profil (Çatııı); kesmeyen ama bakış tarafındaki yüzeyler → izdüşüm dış çizgisi (ÇATI ince)
    mahya_kotu = None
    if bina.cati:
        from shapely.geometry import Polygon as _P

        from bina.geometri.yuzey import izdusum_yuzey, kesit_yuzey
        kesilen_yz, arkada_yz = 0, 0
        arkada_polys = []
        for y in bina.cati.yuzeyler:
            segler = kesit_yuzey(y, hat)
            if segler:
                for s in segler:
                    ogeler.append(KesitOge("cati_kesit", ((round(s.u0 - u0, 1), round(s.z0, 1)), (round(s.u1 - u0, 1), round(s.z1, 1))), False, -1, y.id, 0.0))
                    kesilen_yz += 1
            else:
                c = shapely_e(Cokgen(dis=[Nokta2(x=k.x, y=k.y) for k in y.koseler])).centroid
                if hat.taraf(Nokta2(x=c.x, y=c.y)) > 0:
                    pts = [(u - u0, z) for u, z in izdusum_yuzey(y, hat)]
                    try:
                        poly = _P(pts)
                        if poly.is_valid and poly.area > HASSASIYET_MM:
                            arkada_polys.append(poly)
                    except Exception:
                        pass
            mz = max(k.z for k in y.koseler)
            mahya_kotu = mz if mahya_kotu is None else max(mahya_kotu, mz)
        if arkada_polys:
            birl = unary_union(arkada_polys)
            for q in _parcalar(birl):
                ogeler.append(KesitOge("cati_arkada", _kose(q), True, -1, "cati", 0.0))
                arkada_yz += 1
        bilgi["cati_kesilen_yuzey"], bilgi["cati_arkada"] = kesilen_yz, arkada_yz
        bilgi["mahya_kotu"] = mahya_kotu
    # Kot yazıları
    kx = float(stil["kesit"]["kot_yazi_x_mm"])
    kh = float(stil["kesit"]["kot_yazi_h_mm"])
    kotlar = {0.0}
    for kat in bina.katlar:
        kotlar.add(kat.kot)
        kotlar.add(kat.kot + kat.yukseklik)
    for z in sorted(kotlar):
        metin = "±0.00" if abs(z) < HASSASIYET_MM else f"{'+' if z > 0 else '-'}{abs(z) / 1000.0:.2f}"
        bilgi["yazilar"].append((metin, kx, z, kh, "kot"))
    if mahya_kotu is not None:
        bilgi["yazilar"].append((f"+{mahya_kotu / 1000.0:.2f} (mahya)", kx, mahya_kotu, kh, "kot"))
    return ogeler, bilgi


def kesit_dxf(bina: Bina, hat: Hat, harf: str, stil: dict, yol: Path, notlar_ek: list[str] | None = None) -> dict:
    ogeler, bilgi = kesit_ogeleri(bina, hat, stil)
    c = Cizim(stil.get("birim", "cm"))
    for anahtar in ("kesilen_duvar", "siva", "kesilen_kolon", "kesilen_pencere", "merdiven", "doseme", "kesilen_kiris",
                    "cati_kesit", "cati_arkada", "arkada", "uzak", "kot", "yazi"):
        ad, lw, renk = katman(stil, "kesit", anahtar)
        c.katman(ad, lw, renk)
    for o in ogeler:
        ad, _, _ = katman(stil, "kesit", o.katman)
        c.cokgen(list(o.cokgen), ad, kapali=o.kapali)
    for metin, u, z, h, k in bilgi["yazilar"]:
        c.yazi(metin, u, z, h, katman(stil, "kesit", k)[0])
    # G2: dimensions on drawn geometry only (re-measured by dogrula/olcu_denetim.py)
    yapi = [o for o in ogeler if o.katman not in ("kot", "yazi")]
    olc = olculer(bina, [q for o in yapi for q in o.cokgen],
                  [q for o in ogeler if o.katman in ("kesilen_duvar", "kesilen_kolon") for q in o.cokgen],
                  stil["kesit"], bilgi.get("mahya_kotu"))
    ad_olcu, lw_o, renk_o = katman(stil, "kesit", "olcu")
    c.katman(ad_olcu, lw_o, renk_o)
    olcu_ciz(c, olc, ad_olcu, float(stil["kesit"]["olcu_yazi_h_mm"]))
    bilgi["olcu"] = len(olc)
    ust = max((kat.kot + kat.yukseklik for kat in bina.katlar), default=0.0)
    ust = max(ust, bilgi.get("mahya_kotu") or 0.0)
    c.yazi(stil["kesit"]["baslik"].format(harf=harf), 0.0, ust + 1500.0, float(stil["kesit"]["baslik_h_mm"]), katman(stil, "kesit", "yazi")[0])
    c.kaydet(yol)
    bilgi["sayim"] = dict(c.sayim)
    notlar = [f"KESİT {harf}-{harf} — modelden (Bina v3), DXF okunmadı", f"u kaydırma: {bilgi['u_kaydirma_mm']} mm (hat başlangıcı → en sol kesilen dış yüz)",
              f"kesilen duvar parçası {bilgi['kesilen_duvar']} · kolon {bilgi['kesilen_kolon']} · boşluk {bilgi['kesilen_bosluk']} · arkada {bilgi['arkada']}",
              f"çatı: kesilen yüzey {bilgi.get('cati_kesilen_yuzey', 0)} · arkada görünen {bilgi.get('cati_arkada', 0)} · mahya "
              f"{(bilgi.get('mahya_kotu') or 0) / 1000.0:.2f} m · saçak kotu = en üst kat tavanı"]
    notlar += bilgi["notlar"] + (notlar_ek or [])
    Path(yol).with_name(Path(yol).stem + ".NOTLAR.txt").write_text("\n".join(notlar) + "\n", encoding="utf-8")
    return bilgi
