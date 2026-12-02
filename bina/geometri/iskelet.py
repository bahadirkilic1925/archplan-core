"""Çatı yüzeyleri: dış hat + saçak → straight skeleton → düzlemsel yüzeyler (z = saçak kotu + eğim × dalga cephesi zamanı).

YÖNTEM (kendi yazımız — 5 Eki 2026): OLAY GÜDÜMLÜ DALGA CEPHESİ (Aichholzer). Her köşe x(t) = p + v·(t − t0) ile
hareket eder (v: iki komşu kenarın ofset doğrularında kalma koşulundan, 2×2 doğrusal). Olaylar KAPALI BİÇİMDE çözülür:
kenar olayı (komşu iki köşe çakışır: kenar ölür) ve bölme olayı (içbükey köşe karşı kenara çarpar: cephe ikiye ayrılır).
Aynı andaki olaylar (dik binalarda kural: dikdörtgen ucu, T kanadı) tek seferde işlenir: köşeler kümelenir, düzlemsel
çizgeden yeni çevrimler "en sıkı sağ dönüş" eşlemesiyle kurulur. Anti-paralel kenar çifti çakışınca mahya doğar.
Yüzeyler = polygonize(iskelet + saçak); her yüzey tek kenarın bölgesi → z doğrusal → düzlemsel (şema 0,1 mm'de doğrular).

DENENDİ-ELENDİ: ladybug polyskel (T'de yanlış mahya) · bpypolyskel (derlenmedi) · scikit-geometry/CGAL (yalnız py≤3.9
conda) · GEOS buffer(−t, mitre) dalga cephesi kehaneti olarak: tek seferde buffer ölü kenarların mitre uzantısını ofset
kenarı üzerinde eş doğrusal köşe olarak bırakıyor, 300 mm'lik çıkmalarda 15 mm'lik papyon kıymıkları üretiyor (proje C K1);
adım adım zincirleme buffer ise kıymıkları büyütüp köşeleri kaydırıyor (0,8 mm → son mahya kayboldu).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from shapely.geometry import LineString, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import polygonize, unary_union

from bina.birim import HASSASIYET_MM
from bina.geometri.cokgen import ofset, shapely_e
from bina.sema import CatiYuzeyi, Cokgen, Meta, Nokta2, Nokta3

_TOL = HASSASIYET_MM          # köşe kümeleme toleransı (mm) — olay noktaları kapalı biçimde hesaplanır, 0,1 mm yeter
_KENET = 20 * _TOL        # 2 mm: taban eşleme, kısa kenar eşiği (ölçüldü)
_TABAN_PAY = 10 * _KENET  # 20 mm: yüzeyin ikinci bir saçak kenarıyla bundan uzun örtüşmesi = BİRLEŞMİŞ yüzey (komşu kenara köşe teması ~5 mm ölçüldü)
_OLAY_TOL = 1e-6          # mm: aynı an sayılan olaylar (kapalı biçim; yalnız kayan nokta payı)
_PARALEL = 1e-9           # birim vektörlerde paralellik payı
_IZ = False               # ayıklama izi (notlar'a olay günlüğü)


@dataclass
class IskeletBilgi:
    yuzey: int = 0
    dusen: int = 0
    birlesmis: int = 0
    iskelet_kenar: int = 0
    mahya_kotu: float | None = None
    yuzey_azami_z: float | None = None   # yüzey köşelerinden; mahya_kotu (iskeletten) ile EŞİT olmalı — ayrı kanal
    mahya_uzunluk_mm: float = 0.0
    sacak_kotu: float = 0.0
    kenarlar: list = field(default_factory=list)   # (tur, (x0,y0,z0), (x1,y1,z1))
    sacak_cokgeni: Cokgen | None = None
    notlar: list = field(default_factory=list)


class _Kenar:
    def __init__(self, k: int, a, b):
        self.k = k
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy)
        self.d = (dx / L, dy / L)
        self.n = (-dy / L, dx / L)          # CCW → sol normal içe
        self.c = self.n[0] * a[0] + self.n[1] * a[1]

    def uzaklik(self, p, t: float) -> float:
        return self.n[0] * p[0] + self.n[1] * p[1] - self.c - t


def _ayni_dogru(a: _Kenar, b: _Kenar) -> bool:
    """Aynı doğru üzerinde, aynı yönlü iki kenar (kanat çöktükten sonra TEK dalga cephesi → tek çatı yüzeyi; dar T ölçüldü)."""
    return abs(a.n[0] - b.n[0]) <= _PARALEL and abs(a.n[1] - b.n[1]) <= _PARALEL and abs(a.c - b.c) <= _TOL


def _kesisim(e1: _Kenar, e2: _Kenar, t: float):
    det = e1.n[0] * e2.n[1] - e1.n[1] * e2.n[0]
    if abs(det) < 1e-12:
        return None
    c1, c2 = e1.c + t, e2.c + t
    return ((c1 * e2.n[1] - c2 * e1.n[1]) / det, (e1.n[0] * c2 - e2.n[0] * c1) / det)


def _hiz(a: _Kenar, b: _Kenar):
    """n_a·v = 1, n_b·v = 1 → v. Paralel-aynı yön → n_a (düz ilerler); anti-paralel → None (çarpışma = mahya)."""
    det = a.n[0] * b.n[1] - a.n[1] * b.n[0]
    if abs(det) < _PARALEL:
        return a.n if a.n[0] * b.n[0] + a.n[1] * b.n[1] > 0 else None
    return ((b.n[1] - a.n[1]) / det, (a.n[0] - b.n[0]) / det)


class _Tepe:
    """Dalga cephesi köşesi: x(t) = p + v·(t − t0); eL gelen, eR giden kenar. sanal: bölme olayı için kenar üstü nokta."""
    __slots__ = ("p", "t0", "v", "eL", "eR", "sanal")

    def __init__(self, p, t0, v, eL, eR, sanal=False):
        self.p, self.t0, self.v, self.eL, self.eR, self.sanal = p, t0, v, eL, eR, sanal

    def at(self, t: float):
        if self.v is None:          # anti-paralel çift: köşe doğduğu yerde (çözümü temizlik yapar)
            return self.p
        return (self.p[0] + self.v[0] * (t - self.t0), self.p[1] + self.v[1] * (t - self.t0))


def _icbukey(kenarlar, tepe: _Tepe) -> bool:
    a, b = kenarlar[tepe.eL].d, kenarlar[tepe.eR].d
    return a[0] * b[1] - a[1] * b[0] < -_PARALEL


def _kenar_olayi(a: _Tepe, b: _Tepe, e: _Kenar, simdi: float):
    """a ve b aynı kenar e üzerinde komşu: (b(t) − a(t))·d_e = 0 → t. Yalnız yaklaşıyorlarsa."""
    sb = (b.p[0] - b.v[0] * b.t0, b.p[1] - b.v[1] * b.t0)
    sa = (a.p[0] - a.v[0] * a.t0, a.p[1] - a.v[1] * a.t0)
    c0 = (sb[0] - sa[0]) * e.d[0] + (sb[1] - sa[1]) * e.d[1]
    c1 = (b.v[0] - a.v[0]) * e.d[0] + (b.v[1] - a.v[1]) * e.d[1]
    if c1 >= -1e-12:
        return None
    t = -c0 / c1
    return t if t >= simdi - _OLAY_TOL else None


def _bolme_olayi(r: _Tepe, e: _Kenar, ea: _Tepe, eb: _Tepe, simdi: float):
    """İçbükey r, karşı kenar e'nin ofset doğrusuna çarpar: n_e·r(t) − c_e − t = 0; nokta e'nin o anki parçası içinde olmalı."""
    k = e.n[0] * r.v[0] + e.n[1] * r.v[1] - 1.0
    if k >= -1e-12:
        return None
    s = (r.p[0] - r.v[0] * r.t0, r.p[1] - r.v[1] * r.t0)
    c = e.n[0] * s[0] + e.n[1] * s[1] - e.c
    t = -c / k
    if t < simdi - _OLAY_TOL:
        return None
    q = r.at(t)
    pa, pb = ea.at(t), eb.at(t)
    ua = pa[0] * e.d[0] + pa[1] * e.d[1]
    ub = pb[0] * e.d[0] + pb[1] * e.d[1]
    uq = q[0] * e.d[0] + q[1] * e.d[1]
    if uq < min(ua, ub) - _KENET or uq > max(ua, ub) + _KENET:
        return None
    return t, q


def _birlestir(L: list, i: int, j: int, yeni) -> list:
    """Çevrimsel listede komşu i → j (j = i+1 mod m) köşelerini tek 'yeni' köşeyle değiştir (sıra korunur)."""
    m = len(L)
    if j == (i + 1) % m and i < m - 1:
        return L[:i] + [yeni] + L[i + 2:]
    return [yeni] + L[1:m - 1]        # i son, j ilk


def iskelet(P: Polygon) -> tuple[list[tuple], list[_Kenar], list[str]]:
    """→ (kenar_listesi [(i, j, t0, t1, X0, X1, tur)], kenarlar, notlar). i<j: köşeyi yaratan iki kenar; tur yorunge|mahya.

    Olaylar zaman sırasıyla TEK TEK ve TOPOLOJİK işlenir (açı kuralı yok — DENENDİ-ELENDİ: içbükey köşe çöken kenarın
    ucuna 2 mm içinde çarpınca düzlemsel çizge eşlemesi 'bölme yok' çiftini seçip sonsuz döngüye girdi, gerçek projede t=3440):
      kenar olayı: komşu u(a,b), w(b,c) çakışır → yeni(a,c)
      bölme olayı: içbükey r(a,b) kenar e'ye [ea, eb] çarpar → LAV1 = [r1(e,b), next(r) … ea], LAV2 = [r2(a,e), eb … prev(r)]
      temizlik: çakışan komşu köşeler birleşir (köşe-köşe olayı kendiliğinden); anti-paralel çift (hız yok) → örtüşen
      parça MAHYA, kısa kol silinir (T gövdesi kanat açıklığı kalır); 2 köşeli cephe → mahya; <3 → atılır."""
    pts = list(P.exterior.coords)[:-1]
    # consecutive duplicate vertices give a zero-length edge (division by zero; benchmark messy, dev case 20):
    # drop them, and drop a vertex lying on the straight line through its neighbours (no new direction)
    pts = [q for k, q in enumerate(pts) if math.hypot(q[0] - pts[k - 1][0], q[1] - pts[k - 1][1]) > 1e-6]
    pts = [q for k, q in enumerate(pts)
           if abs((q[0] - pts[k - 1][0]) * (pts[(k + 1) % len(pts)][1] - q[1])
                  - (q[1] - pts[k - 1][1]) * (pts[(k + 1) % len(pts)][0] - q[0])) > 1e-6]
    n = len(pts)
    kenarlar = [_Kenar(k, pts[k], pts[(k + 1) % n]) for k in range(n)]
    notlar: list[str] = []
    cikti: list[tuple] = []

    def hiz(a, b):
        return _hiz(kenarlar[a], kenarlar[b])

    def yay(tepe: _Tepe, X1, t1):
        if tepe.sanal or math.hypot(X1[0] - tepe.p[0], X1[1] - tepe.p[1]) <= _TOL:
            return
        i, j = sorted((tepe.eL, tepe.eR))
        cikti.append((i, j, tepe.t0, t1, tepe.p, X1, "yorunge"))

    def mahya(a, b, X0, X1, t):
        if math.hypot(X1[0] - X0[0], X1[1] - X0[1]) > _TOL:
            i, j = sorted((a, b))
            cikti.append((i, j, t, t, X0, X1, "mahya"))

    lav = []
    for k in range(n):
        eL, eR = (k - 1) % n, k
        lav.append(_Tepe(pts[k], 0.0, hiz(eL, eR) or kenarlar[eR].n, eL, eR))
    lavlar = [lav]
    simdi = 0.0

    def temizle(L: list, t: float) -> list | None:
        """Çakışan komşuları birleştir, anti-paralel çiftleri çöz. → yeni liste ya da None (cephe bitti)."""
        for _ in range(4 * len(L) + 4):
            m = len(L)
            if m < 2:
                for tp in L:
                    yay(tp, tp.at(t), t)
                return None
            if m == 2:
                a, b = L
                pa, pb = a.at(t), b.at(t)
                if math.hypot(pa[0] - pb[0], pa[1] - pb[1]) <= _KENET:      # tepe noktası: cephe bitti
                    X = a.p if a.t0 == t else (b.p if b.t0 == t else pa)     # TEK düğüm koordinatı (1e-8 fark bile polygonize'ı açar)
                    yay(a, X, t)
                    yay(b, X, t)
                    return None
                # yalnız iki kenarlı şerit: tam anti-paralelse mahya; neredeyse anti-paralelse (ÖLÇÜLDÜ gerçek projede 0,04°) iki
                # "köşe" aynı ofset-doğru kesişimidir (aynı hız) → asla buluşmazlar; şerit o anda mahya olarak kapanır
                # (gerçek iskeletin ince kaması ≤ birkaç mm; yatay_ic kuralıyla aynı yargı)
                yay(a, pa, t)
                yay(b, pb, t)
                mahya(a.eR, b.eR, pa, pb, t)
                if a.v is not None and b.v is not None:
                    notlar.append(f"t={t:.1f}: kenar {a.eR}↔{b.eR} tam paralel değil; şerit mahya olarak kapatıldı")
                return None
            # 1) çakışan komşu köşeler
            degisti = False
            for i in range(m):
                u, w = L[i], L[(i + 1) % m]
                pu, pw = u.at(t), w.at(t)
                if math.hypot(pu[0] - pw[0], pu[1] - pw[1]) <= _KENET:
                    # TEK düğüm koordinatı: bu anda doğmuş köşenin yeri korunur (ortalama almak diğer yayların ucuyla
                    # 1 mm'lik boşluk bırakıp polygonize'ı açıyordu — ÖLÇÜLDÜ gerçek projede K1 yüzey 0/6 birleşti)
                    X = u.p if u.t0 == t else (w.p if w.t0 == t else ((pu[0] + pw[0]) / 2, (pu[1] + pw[1]) / 2))
                    yay(u, X, t)
                    yay(w, X, t)
                    yeni = _Tepe(X, t, hiz(u.eL, w.eR), u.eL, w.eR)
                    L = _birlestir(L, i, (i + 1) % m, yeni)
                    degisti = True
                    break
            if degisti:
                continue
            # 2) anti-paralel çift: örtüşen kol
            for i in range(m):
                N = L[i]
                if N.v is not None:
                    continue
                Pa, Pb = L[i - 1], L[(i + 1) % m]
                pN, pa, pb = N.at(t), Pa.at(t), Pb.at(t)
                la, lb = math.hypot(pa[0] - pN[0], pa[1] - pN[1]), math.hypot(pb[0] - pN[0], pb[1] - pN[1])
                if la <= lb:        # Pa'ya kadar mahya; N ve Pa gider, Pa'nın yerine (Pa.eL, N.eR) köşesi
                    mahya(N.eL, N.eR, pN, pa, t)
                    yay(Pa, pa, t)
                    yeni = _Tepe(pa, t, hiz(Pa.eL, N.eR), Pa.eL, N.eR)
                    L = _birlestir(L, (i - 1) % m, i, yeni)
                else:
                    mahya(N.eL, N.eR, pN, pb, t)
                    yay(Pb, pb, t)
                    yeni = _Tepe(pb, t, hiz(N.eL, Pb.eR), N.eL, Pb.eR)
                    L = _birlestir(L, i, (i + 1) % m, yeni)
                degisti = True
                break
            if not degisti:
                return L
        notlar.append(f"t={t:.1f}: temizlik yakınsamadı, cephe atıldı")
        return None

    for _ in range(40 * n + 40):
        if not lavlar:
            break
        en: tuple[Any, ...] | None = None   # (t, tur, L, idx, j, q)
        for L in lavlar:
            m = len(L)
            for idx in range(m):
                a, b = L[idx], L[(idx + 1) % m]
                t = _kenar_olayi(a, b, kenarlar[a.eR], simdi)
                if t is not None and (en is None or t < en[0]):
                    en = (t, "kenar", L, idx, None, None)
            for idx, r in enumerate(L):
                if not _icbukey(kenarlar, r):
                    continue
                for j in range(m):
                    ea, eb = L[j], L[(j + 1) % m]
                    if ea is r or eb is r:
                        continue
                    res = _bolme_olayi(r, kenarlar[ea.eR], ea, eb, simdi)
                    if res is not None and (en is None or res[0] < en[0]):
                        en = (res[0], "bolme", L, idx, j, res[1])
        if en is None:
            notlar.append(f"t={simdi:.1f}: olaysız {len(lavlar)} cephe kaldı (dejenere), atıldı")
            break
        t = max(en[0], simdi)
        L = en[2]
        lavlar.remove(L)
        if en[1] == "kenar":
            idx = en[3]
            u, w = L[idx], L[(idx + 1) % len(L)]
            X = u.at(t)
            yay(u, X, t)
            yay(w, X, t)
            yeni = _Tepe(X, t, hiz(u.eL, w.eR), u.eL, w.eR)
            L2 = temizle(_birlestir(L, idx, (idx + 1) % len(L), yeni), t)
            if L2:
                lavlar.append(L2)
        else:
            idx, j, q = en[3], en[4], en[5]
            r = L[idx]
            e = L[j].eR
            yay(r, q, t)
            m = len(L)
            # r'den sonra ea'ya kadar (ea dahil) ; eb'den prev(r)'ye kadar
            sira = [L[(idx + k_) % m] for k_ in range(1, m)]          # next(r) … prev(r)
            ea_pos = sira.index(L[j])
            L1 = [_Tepe(q, t, hiz(e, r.eR), e, r.eR)] + sira[:ea_pos + 1]
            L2 = [_Tepe(q, t, hiz(r.eL, e), r.eL, e)] + sira[ea_pos + 1:]
            for Lx in (L1, L2):
                Lt = temizle(Lx, t)
                if Lt:
                    lavlar.append(Lt)
        if _IZ:
            notlar.append(f"t={t:.1f} {en[1]} → cephe {[len(L) for L in lavlar]}")
        simdi = t
    return cikti, kenarlar, notlar


def cati_yuzeyleri(dis_hat: Cokgen, sacak_mm: float, egim_yuzde: float, sacak_kotu: float,
                   kimlik_on: str = "cati", meta: Meta | None = None) -> tuple[list[CatiYuzeyi], IskeletBilgi]:
    meta = meta or Meta(kaynak="turetildi", guven="TAHMIN")
    sacak = ofset(dis_hat, float(sacak_mm)) if sacak_mm > 0 else dis_hat
    S = orient(shapely_e(sacak), sign=1.0)
    pts = list(S.exterior.coords)[:-1]
    sacak = Cokgen(dis=[Nokta2(x=x, y=y) for x, y in pts])
    egim = float(egim_yuzde) / 100.0
    bilgi = IskeletBilgi(sacak_kotu=sacak_kotu, sacak_cokgeni=sacak)
    kenar_listesi, kenarlar, notlar = iskelet(S)
    bilgi.notlar = notlar
    bilgi.iskelet_kenar = len(kenar_listesi)
    segs = [LineString([X0, X1]) for (_, _, _, _, X0, X1, _) in kenar_listesi]
    segs += [LineString([pts[k], pts[(k + 1) % len(pts)]]) for k in range(len(pts))]

    # Her yüzey TEK saçak kenarının bölgesidir: tabanı o kenardır. z = saçak kotu + eğim × (kenarın DOĞRUSUNA uzaklık)
    # → yüzey düzlemseldir (iç bükey bölgelerde "halkaya uzaklık" yanlıştır; ölçüldü: T'de 400 mm sapma).
    kenar_segler = [LineString([pts[k], pts[(k + 1) % len(pts)]]) for k in range(len(pts))]
    taban_yuzler: dict[int, list[Polygon]] = {}
    for f in polygonize(unary_union(segs)):
        if not S.buffer(HASSASIYET_MM).covers(f) or f.area < _KENET * _KENET:
            continue
        sinir = f.exterior
        taban = None
        en_uzun = 0.0
        ortusen = 0
        ortusen_k: list[int] = []
        for k, seg in enumerate(kenar_segler):
            ortak = sinir.intersection(seg.buffer(_KENET))
            L = float(ortak.length) if not ortak.is_empty else 0.0
            if L > _TABAN_PAY and not any(_ayni_dogru(kenarlar[k], kenarlar[m]) for m in ortusen_k):
                ortusen += 1
            if L > _TABAN_PAY:
                ortusen_k.append(k)
            if L > en_uzun:
                en_uzun, taban = L, k
        # Doğru iskelet yüzeyi TEK saçak kenarına oturur; birden çoğuna oturan yüzey eksik iskelet kenarının izidir ve
        # "taban kenarına uzaklık" ile kurulan z düzlemsel ÇIKSA DA yanlıştır (ÖLÇÜLDÜ gerçek projede K1: 13 köşeli yüzey, mahya +11,29)
        if taban is None or en_uzun < _KENET or ortusen > 1:
            bilgi.dusen += 1
            bilgi.birlesmis += 1 if ortusen > 1 else 0
            continue
        # eş doğrulu kenarların yüzeyleri aynı düzlemdir → tek yüzey (kanat çökmesinden sonra aradaki dik iskelet çizgisi çatıda yoktur)
        grup = next((g for g in taban_yuzler if _ayni_dogru(kenarlar[g], kenarlar[taban])), taban)
        taban_yuzler.setdefault(grup, []).append(f)
    yuzeyler: list[CatiYuzeyi] = []
    sira = 0
    for taban, parcalar in taban_yuzler.items():
        e = kenarlar[taban]
        birl = unary_union(parcalar)
        for g in ([birl] if birl.geom_type == "Polygon" else [q for q in birl.geoms if q.geom_type == "Polygon"]):
            g = g.simplify(_TOL, preserve_topology=True)
            koseler = [Nokta3(x=x, y=y, z=sacak_kotu + egim * max(0.0, e.uzaklik((x, y), 0.0))) for x, y in list(g.exterior.coords)[:-1]]
            try:
                yuzeyler.append(CatiYuzeyi(id=f"{kimlik_on}-yuzey-{sira}", koseler=koseler, meta=meta))
            except Exception:
                bilgi.dusen += 1
            sira += 1
    bilgi.yuzey = len(yuzeyler)
    bilgi.yuzey_azami_z = max((k.z for y in yuzeyler for k in y.koseler), default=None)
    n = len(pts)
    konveks = set()
    for k in range(n):
        p0, p1, p2 = pts[k - 1], pts[k], pts[(k + 1) % n]
        cross = (p1[0] - p0[0]) * (p2[1] - p1[1]) - (p1[1] - p0[1]) * (p2[0] - p1[0])
        if cross > 0:
            konveks.add((round(p1[0], 1), round(p1[1], 1)))
    mahya_z = None
    mahyalar: list[tuple] = []
    for (i, j, t0, t1, X0, X1, tur) in kenar_listesi:
        if _ayni_dogru(kenarlar[i], kenarlar[j]):
            continue   # eş doğrulu iki kenarın "köşesi" aynı düzlemin içinde kalır; çatıda çizgi yoktur
        za, zb = sacak_kotu + egim * t0, sacak_kotu + egim * t1
        boy = math.hypot(X1[0] - X0[0], X1[1] - X0[1])
        # Gerçek binada karşılıklı duvarlar tam paralel değildir (ÖLÇÜLDÜ gerçek projede 0,4–0,6°): mahya, iki ucu da yüksek ve
        # NEREDEYSE YATAY (eğim boyunca t farkı boyun %5'inden az) iç iskelet kenarıdır; tam paralelde ayrıca t_r kenarı doğar.
        yatay_ic = t0 > HASSASIYET_MM and t1 > HASSASIYET_MM and boy > 0 and abs(t1 - t0) / boy < 0.05
        if tur == "mahya" or yatay_ic:
            bilgi.mahya_uzunluk_mm += boy
            mahya_z = max(mahya_z or max(za, zb), max(za, zb))
            mahyalar.append(((X0[0], X0[1], za), (X1[0], X1[1], zb)))
            continue
        elif t0 <= HASSASIYET_MM:
            kose = (round(X0[0], 1), round(X0[1], 1))
            t_ = "kalca" if kose in konveks else "dere"
        else:
            t_ = "kalca"
        bilgi.kenarlar.append((t_, (X0[0], X0[1], za), (X1[0], X1[1], zb)))
    # ardışık eş doğrusal mahya parçaları tek mahya (dar T: gövde mahyası kanat altında kesintisiz)
    degisti = True
    while degisti and len(mahyalar) > 1:
        degisti = False
        for a_ in range(len(mahyalar)):
            for b_ in range(a_ + 1, len(mahyalar)):
                A, B = mahyalar[a_], mahyalar[b_]
                for ua, ub in ((1, 0), (0, 1), (0, 0), (1, 1)):
                    if math.hypot(A[ua][0] - B[ub][0], A[ua][1] - B[ub][1]) <= _TOL and abs(A[ua][2] - B[ub][2]) <= _TOL:
                        P0, P1 = A[1 - ua], B[1 - ub]
                        d1 = (A[1][0] - A[0][0], A[1][1] - A[0][1])
                        d2 = (P1[0] - P0[0], P1[1] - P0[1])
                        if abs(d1[0] * d2[1] - d1[1] * d2[0]) <= _TOL * math.hypot(*d2):
                            mahyalar[a_] = (P0, P1)
                            del mahyalar[b_]
                            degisti = True
                            break
                if degisti:
                    break
            if degisti:
                break
    for A, B in mahyalar:
        bilgi.kenarlar.append(("mahya", A, B))
    for k in range(n):
        a, b = pts[k], pts[(k + 1) % n]
        bilgi.kenarlar.append(("sacak", (a[0], a[1], sacak_kotu), (b[0], b[1], sacak_kotu)))
    if mahya_z is None and yuzeyler:
        mahya_z = max(k.z for y in yuzeyler for k in y.koseler)
    bilgi.mahya_kotu = mahya_z
    bilgi.mahya_uzunluk_mm = round(bilgi.mahya_uzunluk_mm, 1)
    return yuzeyler, bilgi
