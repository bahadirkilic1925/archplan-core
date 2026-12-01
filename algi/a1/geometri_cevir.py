"""Eski okuyucu kayıtları → v3 prizma/mahal. Saf fonksiyonlar; DXF yok. Birim: çizim → mm (Cerceve)."""
from __future__ import annotations
import math
from dataclasses import dataclass
from typing import Optional
from shapely.geometry import Point
from bina.sema import Nokta2, Cokgen, Prizma, Mahal, Meta
from bina.geometri.cokgen import shapely_e


@dataclass(frozen=True)
class Cerceve:
    """Çizim koordinatı → bina koordinatı (mm). x_bina = (x + oteleme_x) · olcek_mm."""
    olcek_mm: float
    oteleme: tuple[float, float]

    def nokta(self, x: float, y: float) -> Nokta2:
        return Nokta2(x=(x + self.oteleme[0]) * self.olcek_mm, y=(y + self.oteleme[1]) * self.olcek_mm)

    def uz(self, v_cizim: float) -> float:
        return v_cizim * self.olcek_mm


def aci_ekseni(aci_derece: float):
    r = math.radians(aci_derece)
    tx, ty = math.cos(r), math.sin(r)
    return tx, ty, -ty, tx


def _dikdortgen(c: Cerceve, u0, u1, v0, v1, tx, ty, nx, ny) -> Cokgen:
    pts = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
    return Cokgen(dis=[c.nokta(u * tx + v * nx, u * ty + v * ny) for u, v in pts])


def _siva_paylari(g: dict) -> tuple[float, float]:
    """katman_cm listesinde gövde = govde_cm'e en yakın katman; öncesi/sonrası sıva. ([20, 2.5] → (0, 2.5); [2.5, 20, 2.5] → (2.5, 2.5))"""
    kat = [float(x or 0) for x in (g.get("katman_cm") or [])]
    govde = float(g.get("govde_cm") or 0)
    if not kat or govde <= 0:
        return 0.0, 0.0
    i = min(range(len(kat)), key=lambda j: abs(kat[j] - govde))
    return sum(kat[:i]), sum(kat[i + 1:])


def govde_prizma(g: dict, c: Cerceve, z0: float, yuk: float, ic_nokta: tuple[float, float] | None = None) -> tuple[Prizma, Prizma]:
    """Duvar gövdesi (çizgi demeti, açı) → (sıvalı prizma, kaba prizma).

    Kaba: kalınlıkta sıva katmanları içe alınır; katman SIRASI v0→v1 yönündedir (okuyucunun `katman_cm` sırası —
    ÖLÇÜLDÜ gerçek projede K0.G005 [20, 2.5]: sıva v1 tarafında = DIŞ yüz; plan kanalı 20 cm iç şeridi bina hattı sayıyor.
    "sıva iç yüze" varsayımı DENENDİ-ELENDİ 5 Eki: n=1'de ters çıktı, sıra doğru çıktı). `ic_nokta` artık kullanılmaz.
    UZUNLUKTA her iki uç kendi sıvası kadar kısalır — köşede sıva döner, kaba gövde komşu duvarın kaba yüzünde biter
    (ÖLÇÜLDÜ gerçek projede: kaba uç ile komşu duvar kaba yüzü 0,6 mm içinde).
    """
    tx, ty, nx, ny = aci_ekseni(float(g.get("aci") or 0.0))
    us, vs = [], []
    for x1, y1, x2, y2 in g["cizgiler"]:
        for x, y in ((x1, y1), (x2, y2)):
            us.append(x * tx + y * ty)
            vs.append(x * nx + y * ny)
    u0, u1, v0, v1 = min(us), max(us), min(vs), max(vs)
    sivali = Prizma(taban=_dikdortgen(c, u0, u1, v0, v1, tx, ty, nx, ny), z0=z0, yukseklik=yuk)
    s0, s1 = _siva_paylari(g)  # katman sırası = v0 → v1
    boy_pay = max(s0, s1)
    ku0, ku1 = u0 + boy_pay, u1 - boy_pay
    if (v1 - s1) > (v0 + s0) and ku1 > ku0:
        kaba = Prizma(taban=_dikdortgen(c, ku0, ku1, v0 + s0, v1 - s1, tx, ty, nx, ny), z0=z0, yukseklik=yuk)
    else:
        kaba = sivali
    return sivali, kaba


def kolon_prizma(k: dict, c: Cerceve, z0: float, yuk: float) -> Prizma:
    """Kolon: merkez + kısa/uzun kenar + açı. VARSAYIM: uzun kenar `aci` yönünde (S2 PNG'siyle doğrulanır)."""
    cx, cy = k["merkez"]
    tx, ty, nx, ny = aci_ekseni(float(k.get("aci") or 0.0))
    uz, ks = float(k["uzun_cm"]) / 2, float(k["kisa_cm"]) / 2
    pts = [(-uz, -ks), (uz, -ks), (uz, ks), (-uz, ks)]
    return Prizma(taban=Cokgen(dis=[c.nokta(cx + u * tx + v * nx, cy + u * ty + v * ny) for u, v in pts]), z0=z0, yukseklik=yuk)


def bosluk_prizma(b: dict, govdeler: list[tuple[str, Prizma]], c: Cerceve, z0: float,
                  azami_uzaklik_mm: float = 300.0) -> tuple[Optional[Prizma], str]:
    """Boşluk → (prizma, duvar_id) ya da (None, neden). neden ∈ {'yukseklik', 'duvar'}.
    Derinlik en yakın PARALEL gövdenin kalınlığı; gövde `azami_uzaklik_mm`den uzaksa boşluk duvarsızdır (uydurma yok)."""
    h = (b.get("yukseklik_cm") or {}).get("deger")
    if h is None:
        return None, "yukseklik"
    if not govdeler:
        return None, "duvar"
    cx, cy = b["orta"]
    orta = c.nokta(cx, cy)
    # Aday gövde: boşluk yönüne PARALEL (±15°) olanlar arasında en yakın; paralel yoksa en yakın.
    # (ÖLÇÜLDÜ S2: salt en-yakın seçimi köşelerde dik duvarı seçiyor → örtüşme 0,48, proje A 6 / proje B 7 D3.)
    yon = b.get("yon")
    adaylar = govdeler
    if yon and (abs(float(yon[0])) + abs(float(yon[1]))) > 0:
        b_aci = math.degrees(math.atan2(float(yon[1]), float(yon[0]))) % 180.0
        paralel = []
        for gid_, gp_ in govdeler:
            ps_ = gp_.taban.dis
            e1 = (ps_[1].x - ps_[0].x, ps_[1].y - ps_[0].y)
            e2 = (ps_[2].x - ps_[1].x, ps_[2].y - ps_[1].y)
            uz_ = e1 if math.hypot(*e1) >= math.hypot(*e2) else e2
            g_aci = math.degrees(math.atan2(uz_[1], uz_[0])) % 180.0
            fark = abs(g_aci - b_aci)
            fark = min(fark, 180.0 - fark)
            if fark <= 15.0:
                paralel.append((gid_, gp_))
        if paralel:
            adaylar = paralel
    gid, gp = min(adaylar, key=lambda gp: shapely_e(gp[1].taban).distance(Point(orta.x, orta.y)))
    if shapely_e(gp.taban).distance(Point(orta.x, orta.y)) > azami_uzaklik_mm:
        return None, "duvar"  # ÖLÇÜLDÜ S2: uzak duvara yansıtılan boşluk örtüşme 0,00 veriyordu (proje B ve D)
    # Boşluk DUVARIN İÇİNDE yaşar: ekseni duvarın uzun kenarı, merkezi duvar orta çizgisine izdüşüm.
    # (Eski okuyucunun `yon`u ~1° sapıyor ve `orta` sıva yüzüne yakın; ölçüldü S2: D3 örtüşme < 0,99 → 26 ihlal.)
    ps = gp.taban.dis
    k1 = (ps[1].x - ps[0].x, ps[1].y - ps[0].y)
    k2 = (ps[2].x - ps[1].x, ps[2].y - ps[1].y)
    L1, L2 = math.hypot(*k1), math.hypot(*k2)
    uzun, derinlik = (k1, L2) if L1 >= L2 else (k2, L1)
    Lu = math.hypot(*uzun) or 1.0
    tx, ty = uzun[0] / Lu, uzun[1] / Lu
    nx, ny = -ty, tx
    mx = sum(p.x for p in ps) / 4.0
    my = sum(p.y for p in ps) / 4.0
    u_orta = (orta.x - mx) * tx + (orta.y - my) * ty  # duvar ekseni boyunca konum; normal yönü duvar merkezine çekilir
    ox, oy = mx + u_orta * tx, my + u_orta * ty
    g = c.uz(float(b["genislik_cm"])) / 2
    d = derinlik / 2
    pts = [(-g, -d), (g, -d), (g, d), (-g, d)]
    taban = Cokgen(dis=[Nokta2(x=ox + u * tx + v * nx, y=oy + u * ty + v * ny) for u, v in pts])
    den = (b.get("denizlik_cm") or {}).get("deger")
    z_alt = z0 + (c.uz(float(den)) if den is not None else 0.0)
    return Prizma(taban=taban, z0=z_alt, yukseklik=c.uz(float(h))), gid


def _halka(c: Cerceve, noktalar) -> list[Nokta2]:
    dis = [c.nokta(x, y) for x, y in noktalar]
    if len(dis) > 1 and dis[0] == dis[-1]:
        dis = dis[:-1]
    return dis


def bolge_mahal(bo: dict, c: Cerceve) -> Mahal:
    dis = _halka(c, bo["sinir"])
    delikler = [_halka(c, d) for d in (bo.get("delikler") or [])]
    ad_k = bo.get("ad")
    ad = ad_k.get("deger") if isinstance(ad_k, dict) else ad_k
    yer_tutucu = isinstance(ad_k, dict) and ad_k.get("kaynak") == "yer_tutucu"   # "ODA 1" gibi uydurulmamış ad: DOĞRULANDI DEĞİL (S5b)
    return Mahal(id=bo["kimlik"], ad=ad, sinir=Cokgen(dis=dis, delikler=delikler),
                 meta=Meta(kaynak="cizili", guven="DOGRULANDI" if (ad and not yer_tutucu) else "TAHMIN",
                           kanit=[bo["kimlik"]] + (["ad: yer tutucu (bölgeye oda adı düşmedi)"] if yer_tutucu else [])))


def kova_prizma(kv: dict, c: Cerceve, z0: float, yuk: float) -> Prizma:
    return Prizma(taban=Cokgen(dis=_halka(c, kv["sinir"])), z0=z0, yukseklik=yuk)
