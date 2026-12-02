"""Yapı sınıfları: çatı parametreleri (beyan > varsayılan değer+soru), döşeme ve kiriş prizmaları, çatı yüzeyleri, teras."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from shapely.ops import unary_union

from bina.birim import HASSASIYET_MM
from bina.geometri.cokgen import shapely_den, shapely_e
from bina.geometri.iskelet import cati_yuzeyleri
from bina.sema import Cati, CatiYuzeyi, Cokgen, Doseme, Guven, Kat, Kiris, Meta, Nokta3, Prizma, Soru

KOK = Path(__file__).resolve().parents[2]


def kurallar() -> dict:
    return yaml.safe_load((KOK / "kurallar" / "yapi.yaml").read_text(encoding="utf-8"))


def cati_parametreleri(proje: dict | None, kr: dict | None = None) -> tuple[float, float, str, Meta, list[Soru]]:
    """→ (egim_yuzde, sacak_mm, tip, meta, sorular). Beyan varsa DOĞRULANDI; yoksa yaml TAHMİN + soru."""
    proje = proje or {}
    kr = kr or kurallar()
    c = kr["cati"]
    sorular: list[Soru] = []
    kaynaklar = []
    egim = proje.get("cati_egimi")
    if egim is None:
        egim = float(c["egim_yuzde"])
        sorular.append(Soru(nerede="çatı", ne="çatı eğimi", ayrinti=f"beyan yok; varsayılan değer %{egim:g} (kurallar/yapi.yaml) GEÇİCİ"))
        kaynaklar.append("egim:kurallar/yapi.yaml")
    else:
        egim = float(egim)
        kaynaklar.append("egim:proje.yaml")
    sacak = proje.get("sacak_genisligi", proje.get("sacak"))
    if sacak is None:
        sacak = float(c["sacak_m"])
        sorular.append(Soru(nerede="çatı", ne="saçak genişliği", ayrinti=f"beyan yok; varsayılan değer {sacak:g} m (kurallar/yapi.yaml) GEÇİCİ"))
        kaynaklar.append("sacak:kurallar/yapi.yaml")
    else:
        sacak = float(sacak)
        kaynaklar.append("sacak:proje.yaml")
    tip = str(proje.get("cati_tipi") or c["tip"])
    lo, hi = c["egim_aralik"]
    if not (lo <= egim <= hi):
        sorular.append(Soru(nerede="çatı", ne="çatı eğimi aralık dışı", ayrinti=f"%{egim:g} ∉ [{lo}, {hi}]; çatı üretilmedi"))
    guven: Guven = "DOGRULANDI" if all(k.endswith("proje.yaml") for k in kaynaklar) else "TAHMIN"
    meta = Meta(kaynak="beyan" if guven == "DOGRULANDI" else "cikarim", guven=guven, kanit=kaynaklar)
    return egim, sacak * 1000.0, tip, meta, sorular


def doseme_kiris(kat: Kat, doseme_mm: float, kiris_mm: float, en_ust: bool,
                 merdiven_bosluklari: list[Cokgen] | None = None) -> tuple[list[Doseme], list[Kiris]]:
    """Döşeme: [kot−d, kot] (kat kotu = döşeme üstü) + en üst katta tavan döşemesi [üst−d, üst].
    Kiriş: her duvarın kaba tabanı × [üst−d−h, üst−d] (kiriş döşemeyi taşır; B/D projeleri bitmiş: kiriş altı = taban − 0,50).
    `merdiven_bosluklari`: wells of the flights arriving from the storey below (G1); the floor slab is open over them."""
    meta = Meta(kaynak="turetildi", guven="TAHMIN", yuzey="kaba_yapi", kanit=["kurallar/yapi.yaml"])
    taban = kat.dis_hat
    if merdiven_bosluklari:
        dis = shapely_e(kat.dis_hat)
        delik = [shapely_e(c) for c in merdiven_bosluklari if dis.contains(shapely_e(c))]
        if delik:
            taban = shapely_den(dis.difference(unary_union(delik)))
    dosemeler = [Doseme(id=f"kat{kat.no}-doseme", prizma=Prizma(taban=taban, z0=kat.kot - doseme_mm, yukseklik=doseme_mm), meta=meta)]
    ust = kat.kot + kat.yukseklik
    if en_ust:
        dosemeler.append(Doseme(id=f"kat{kat.no}-tavan-doseme", prizma=Prizma(taban=kat.dis_hat, z0=ust - doseme_mm, yukseklik=doseme_mm), meta=meta))
    kirisler = []
    for d in kat.duvarlar:
        if getattr(d, "rol", "duvar") == "parapet":   # balkon parapeti: üstü açık, tavan kirişi yok (S5b)
            continue
        taban = (d.kaba_prizma or d.prizma).taban
        kirisler.append(Kiris(id=f"kat{kat.no}-kiris-{d.id.split('-')[-1]}", prizma=Prizma(taban=taban, z0=ust - doseme_mm - kiris_mm, yukseklik=kiris_mm), meta=meta))
    return dosemeler, kirisler


def kat_tabani_paylas(katlar: list[Kat], kademe: bool | None, ortusme: float) -> tuple[list[Soru], dict]:
    """Tasarım kuralı: kademe YALNIZ beyanla. Beyan yoksa katlar aynı kolon izini ve tabanı paylaşır: kolon izi
    en tam kat (en çok kolon) REFERANS; referansın kolonlarından biri bir katta devam etmiyorsa o katın okuması eksik sayılır,
    dış hattı referansın dış hattıyla DEĞİŞTİRİLİR (GEÇİCİ, ÇELİŞKİ + soru). kademe=True → dokunulmaz. → (sorular, bilgi)."""
    from bina.geometri.cokgen import alan as _alan
    from bina.geometri.cokgen import kesisim_alani
    sorular: list[Soru] = []
    bilgi: dict[str, Any] = {"referans": None, "degisen": []}
    if kademe is True or len(katlar) < 2 or not any(k.kolonlar for k in katlar):
        return sorular, bilgi
    def gecici(k: Kat) -> bool:   # dış hat geçici mi (ayrık kütle seçimi / sınır kutusu)
        return any(("ayrık kütle" in x) or ("sınır kutusu" in x) or ("GEÇİCİ" in x) for x in (k.meta.kanit or []))
    ref = max(katlar, key=lambda k: (not gecici(k), len(k.kolonlar), _alan(k.dis_hat)))
    bilgi["referans"] = ref.no
    for kat in katlar:
        if kat is ref:
            continue
        eksik = 0
        for a in ref.kolonlar:
            en_iyi = max((kesisim_alani(a.prizma.taban, k.prizma.taban) for k in kat.kolonlar), default=0.0)
            if en_iyi / max(_alan(a.prizma.taban), 1e-9) < ortusme:
                eksik += 1
        # beyan 'kademe: yok' + bu katın dış hattı geçici (ayrık kütle / kutu) → kolon izi tam olsa da taban referanstan
        # (ÖLÇÜLDÜ proje B: pafta onarımından sonra 1. kat 9/9 kolon ama duvarlar iki ayrık parça → 38 m² seçiliyordu)
        if eksik == 0 and not (kademe is False and gecici(kat) and not gecici(ref)):
            continue
        eski_alan = _alan(kat.dis_hat) / 1e6
        ek_gecici = ", dış hat geçiciydi" if gecici(kat) else ""
        kat.dis_hat = ref.dis_hat.model_copy(deep=True)
        kat.meta = Meta(kaynak="cikarim", guven="CELISKI", yuzey=kat.meta.yuzey,
                        kanit=list(kat.meta.kanit) + [f"GEÇİCİ: dış hat kat {ref.no}'den alındı — kolon izi eksik {eksik}/{len(ref.kolonlar)}{ek_gecici}, kademe beyanı: {'yok' if kademe is False else 'verilmedi'}; okunan taban {eski_alan:.1f} m²"])
        bilgi["degisen"].append((kat.no, eksik, len(ref.kolonlar)))
        sorular.append(Soru(nerede=f"kat {kat.no}", ne="kolon sürekliliği / kademe",
                            ayrinti=((f"kat {ref.no}'nin {eksik}/{len(ref.kolonlar)} kolonu bu katta devam etmiyor; " if eksik else "kolon izi tam ama dış hat ayrık parçalardan (geçici); ")
                                     + ("beyan 'kademe: yok' → okuma eksik; taban" if kademe is False else "kademe beyanı verilmedi → taban") + f" kat {ref.no}'den alındı (GEÇİCİ)"
                                     + ("" if kademe is False else ". Okuma eksik mi, kademe mi? (proje.yaml kademe: var/yok)"))))
    return sorular, bilgi


def cati_kur(katlar: list[Kat], egim: float, sacak_mm: float, meta: Meta) -> tuple[Cati | None, list[Soru], dict]:
    """En üst katın dış hattından kırma çatı; alt katların üst kattan taşan kısmı TERAS (düz, kat tavanı, TAHMİN+soru)."""
    sorular: list[Soru] = []
    if not katlar:
        return None, sorular, {}
    ust = max(katlar, key=lambda k: k.no)
    sacak_kotu = ust.kot + ust.yukseklik
    sade = float(kurallar()["cati"].get("dis_hat_sadelestirme_mm", 0.0))
    taban = shapely_den(shapely_e(ust.dis_hat).simplify(sade, preserve_topology=True)) if sade > 0 else ust.dis_hat
    yuzeyler, bilgi = cati_yuzeyleri(taban, sacak_mm, egim, sacak_kotu, kimlik_on=f"cati-k{ust.no}", meta=meta)
    if bilgi.dusen:
        sorular.append(Soru(nerede="çatı", ne="çatı yüzeyi", ayrinti=f"{bilgi.dusen} yüzey kurulamadı (iskelet; {bilgi.birlesmis} birleşmiş yüzey = eksik iskelet kenarı)"))
    # İKİ KANAL: yüzey köşelerinden en yüksek nokta ↔ iskelet kenarlarından mahya kotu. Düzlemsellik tek başına yetmez
    # (ÖLÇÜLDÜ gerçek projede: birleşmiş yüzey kusursuz düzlemsel, tepesi +11,29 iken iskelet mahyası +8,57 gösterdi).
    if bilgi.yuzey_azami_z is not None and bilgi.mahya_kotu is not None and abs(bilgi.yuzey_azami_z - bilgi.mahya_kotu) > HASSASIYET_MM:
        sorular.append(Soru(nerede="çatı", ne="mahya iki kanal uyuşmuyor",
                            ayrinti=f"yüzey tepe {bilgi.yuzey_azami_z:.1f} ≠ iskelet mahya {bilgi.mahya_kotu:.1f} mm — çatı ÇELİŞKİ"))
    teras_meta = Meta(kaynak="cikarim", guven="TAHMIN", kanit=["alt kat üst kattan taşıyor; teras varsayıldı (açık soru)"])
    n_teras = 0
    for kat in katlar:
        if kat.no == ust.no:
            continue
        ustteki = next((k for k in katlar if k.no == kat.no + 1), None)
        if ustteki is None:
            continue
        fark = shapely_e(kat.dis_hat).difference(shapely_e(ustteki.dis_hat))
        from shapely.geometry import MultiPolygon, Polygon
        parcalar = [fark] if isinstance(fark, Polygon) else (list(fark.geoms) if isinstance(fark, MultiPolygon) else [])
        z = kat.kot + kat.yukseklik
        for i, p in enumerate(parcalar):
            if p.is_empty or p.area < 1e6:  # < 1 m²: sıva/kenar artığı
                continue
            c = shapely_den(p)
            yuzeyler.append(CatiYuzeyi(id=f"teras-k{kat.no}-{i}", koseler=[Nokta3(x=q.x, y=q.y, z=z) for q in c.dis], meta=teras_meta))
            n_teras += 1
    if n_teras:
        sorular.append(Soru(nerede="çatı", ne="teras", ayrinti=f"{n_teras} alt kat parçası üst kattan taşıyor; düz teras varsayıldı (çatı mı, teras mı?)"))
    cati = Cati(yuzeyler=yuzeyler, egim_yuzde=egim, sacak=sacak_mm, meta=meta)
    return cati, sorular, {"mahya_kotu": bilgi.mahya_kotu, "yuzey_azami_z": bilgi.yuzey_azami_z, "mahya_uzunluk_mm": bilgi.mahya_uzunluk_mm,
                           "yuzey": bilgi.yuzey, "dusen": bilgi.dusen, "birlesmis": bilgi.birlesmis,
                           "teras": n_teras, "kenarlar": bilgi.kenarlar, "sacak_cokgeni": bilgi.sacak_cokgeni, "sacak_kotu": sacak_kotu}


def _ad_normal(ad: str | None) -> str:
    tr = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    return (ad or "").translate(tr).upper().strip()


def parapetleri_isaretle(kat: Kat, kr: dict | None = None) -> tuple[list[Soru], dict]:
    """Balkon/teras PARAPETİ (S5b, 5 Eki 2026). Modelde parapet kavramı yoktu: balkonun dış duvarı tam kat yüksekliğinde
    duvar sayılıyor, görünüşte arkasındaki doğramaları örtüyor, kesitte kata kadar çıkıyordu (ÖLÇÜLDÜ gerçek projede ön cephe: 26/30
    doğrama örtülü, örten duvarlar 5,05 m × 15 cm, BALKON mahaline bitişik).
    Kural (kurallar/yapi.yaml parapet): dış hattaki bir duvar
      (a) adı BALKON/TERAS olan mahale bitişikse → parapet (yükseklik kuraldan, TAHMİN; kat başına tek soru), ya da
      (b) adı YER TUTUCU (DOĞRULANMAMIŞ) bir bölgeye bitişik ve kalınlığı azami_kalinlik'i aşmıyorsa → parapet ADAYI
          (TAHMİN + "balkon mu" sorusu — kalın duvar adaydır demek sessiz seçim olurdu, o yüzden yalnız ince).
    Duvar YERİNDE değiştirilir: rol="parapet", prizma ve kaba_prizma yüksekliği parapet yüksekliği. → (sorular, bilgi)."""
    from shapely.geometry import LineString
    kr = kr or kurallar()
    pk = kr["parapet"]
    yuk = float(pk["yukseklik_m"]) * 1000.0
    azami = float(pk["azami_kalinlik_m"]) * 1000.0
    adlar = {_ad_normal(a) for a in pk.get("mahal_adlari", [])}
    sorular: list[Soru] = []
    bilgi: dict[str, Any] = {"parapet": 0, "aday": 0, "ids": []}
    tol = 20.0  # mm: sıva/kapatma payı — dış hat sıvalı yüzden kurulur, kaba yüz 0–50 mm içeride kalabilir
    dis_sinir = LineString(list(shapely_e(kat.dis_hat).exterior.coords))
    mahal_poly = [(m, shapely_e(m.sinir)) for m in kat.mahaller]
    aday_sorusu: set[str] = set()
    for d in kat.duvarlar:
        if getattr(d, "rol", "duvar") == "parapet":
            continue
        poly = shapely_e((d.kaba_prizma or d.prizma).taban)
        if poly.is_empty:
            continue
        # dış hattaki duvar: gövdenin tolerans içinde dış sınıra değen kısmı boyunun en az yarısı
        uz = max(poly.length / 2.0 - d.kalinlik, 1.0)
        temas = poly.buffer(tol + d.kalinlik * 0.5).intersection(dis_sinir).length
        if temas < 0.5 * uz:
            continue
        # bitişik = mahal SINIRLARIYLA paylaşılan kenar, SINIF BAŞINA TOPLANIR, duvar boyunun en az yarısı (köşe teması
        # bitişiklik değildir; tek parapet iki balkonu birden sınırlayabilir — ÖLÇÜLDÜ gerçek projede K1.G018: iki balkon, her biri < %50)
        serit = poly.buffer(tol + d.kalinlik * 0.5)
        paylas = [(m, serit.intersection(LineString(list(mp.exterior.coords))).length) for m, mp in mahal_poly]
        ince = d.kalinlik <= azami + HASSASIYET_MM
        balkon = [m for m, L in paylas if L > 0 and _ad_normal(m.ad) in adlar]
        aday = [m for m, L in paylas if L > 0 and m.meta.guven != "DOGRULANDI" and ince and _ad_normal(m.ad) not in adlar]
        if sum(L for m, L in paylas if m in balkon) < 0.5 * uz:
            balkon = []
        if sum(L for m, L in paylas if m in aday) < 0.5 * uz:
            aday = []
        if balkon and not ince:
            # BALKON'a bitişik ama kalın (ÖLÇÜLDÜ gerçek projede K1: 350 mm balkon yan duvarları): odanın dış duvarı balkonun yanından
            # geçiyor olabilir → parapet DEĞİL, duvar kalır; sessiz seçim olmasın diye soru (kat başına değil, duvar başına: yer belli)
            sorular.append(Soru(nerede=f"kat {kat.no}:{d.id.split('-')[-1]}", ne="parapet mi duvar mı",
                                ayrinti=f"{balkon[0].ad} ({balkon[0].id}) bitişiğindeki dış duvar {d.kalinlik:.0f} mm (> {azami:.0f}); tam duvar sayıldı"))
            continue
        if not balkon and not aday:
            continue
        m = (balkon or aday)[0]
        kanit = list(d.meta.kanit) + [f"parapet: mahal {m.ad or m.id} ({m.id}){'' if balkon else ' adsız, duvar ince'}",
                                      f"yükseklik kurallar/yapi.yaml parapet {yuk/1000:.2f} m"]
        z0 = d.prizma.z0
        d.prizma = Prizma(taban=d.prizma.taban, z0=z0, yukseklik=yuk)
        if d.kaba_prizma is not None:
            d.kaba_prizma = Prizma(taban=d.kaba_prizma.taban, z0=d.kaba_prizma.z0, yukseklik=yuk)
        d.rol = "parapet"
        d.meta = Meta(kaynak="turetildi", guven="TAHMIN", yuzey=d.meta.yuzey, kanit=kanit)
        bilgi["ids"].append(d.id)
        if balkon:
            bilgi["parapet"] += 1
        else:
            bilgi["aday"] += 1
            if m.id not in aday_sorusu:
                aday_sorusu.add(m.id)
                sorular.append(Soru(nerede=f"kat {kat.no}:{m.id}", ne="balkon mu",
                                    ayrinti=f"adsız bölge {m.ad or m.id}: dış duvarı {d.kalinlik:.0f} mm; balkon/teras sayılıp parapet ({yuk/1000:.2f} m) varsayıldı (GEÇİCİ). Balkon mu, oda mı?"))
    if bilgi["parapet"]:
        sorular.append(Soru(nerede=f"kat {kat.no}", ne="parapet yüksekliği",
                            ayrinti=f"{bilgi['parapet']} balkon/teras parapeti; yükseklik {yuk/1000:.2f} m (varsayılan kural) GEÇİCİ"))
    return sorular, bilgi
