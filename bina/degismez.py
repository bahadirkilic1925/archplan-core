"""Fiziksel değişmezler — modelin kabul sınavı: `kontrol` ihlalleri listeler; boş liste = kabul.

Not (6 Ara 2026): `kontrol` bugün yalnız testlerden çağrılır, `pipeline.run` onu çalıştırmaz; ihlalli bir model
yine çizim üretir (yol haritası V9).

Hata sınıfı 'sessizce yanlış değer'dir (G1 hükmü); sayaç değil bu değişmezler yakalar.
Sabitler kurallar/degismez.yaml'da (S2); kodda eşik literal'i yok (bekçi).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml
from shapely.ops import unary_union

from bina.birim import HASSASIYET_MM
from bina.geometri.cokgen import alan, icinde, kesisim_alani, shapely_e
from bina.sema import Bina

_KURALLAR_YOLU = Path(__file__).resolve().parents[1] / "kurallar" / "degismez.yaml"


def _kurallar() -> dict:
    return yaml.safe_load(_KURALLAR_YOLU.read_text(encoding="utf-8"))


@dataclass(frozen=True)
class Ihlal:
    kod: str
    eleman_id: str
    mesaj: str
    deger: float | None = None


def kontrol(bina: Bina) -> list[Ihlal]:
    kr = _kurallar()
    ortusme_kolon = float(kr["ortusme_kolon"])
    ortusme_bosluk = float(kr["ortusme_bosluk"])
    d4_pay = float(kr.get("d4_pay_mm", HASSASIYET_MM))
    ihl: list[Ihlal] = []
    # D8 (G4): every element's base is a valid polygon of positive area. Checked first and alone: the other rules
    # cut and unite bases, and GEOS raises on an invalid one; the model is rejected either way.
    for kat in bina.katlar:
        for e in [*kat.duvarlar, *kat.kolonlar, *kat.kirisler, *kat.dosemeler, *kat.bosluklar, *kat.merdivenler]:
            g = shapely_e(e.prizma.taban)
            if not g.is_valid or g.area <= 0:
                ihl.append(Ihlal("D8_TABAN_GECERLI", e.id, "eleman tabanı geçerli bir çokgen değil", g.area))
    if ihl:
        return ihl
    for k0, k1 in zip(bina.katlar, bina.katlar[1:]):
        fark = abs((k0.kot + k0.yukseklik) - k1.kot)
        if fark > HASSASIYET_MM:
            ihl.append(Ihlal("D1_KAT_KOT", f"kat{k0.no}", f"kat {k0.no} üstü {k0.kot + k0.yukseklik} ≠ kat {k1.no} kotu {k1.kot}", fark))
    for kat in bina.katlar:
        sp = shapely_e(kat.dis_hat)
        if not sp.is_valid or sp.area <= 0:
            ihl.append(Ihlal("D5_DISHAT_GECERLI", f"kat{kat.no}", "dış hat geçersiz", sp.area))
        if kat.pafta_kutu is not None and not icinde(kat.dis_hat, kat.pafta_kutu, pay=HASSASIYET_MM):
            ihl.append(Ihlal("D7_DISHAT_PAFTADA", f"kat{kat.no}", "dış hat pafta kutusunu kesiyor"))
        if kat.meta.guven != "CELISKI":  # dış hat geçici/işaretliyse (çok kütle, kutu) D4 yargılanamaz; soru zaten açık
            for d in kat.duvarlar:
                if not icinde(d.prizma.taban, kat.dis_hat, pay=d4_pay):
                    ihl.append(Ihlal("D4_DUVAR_DISHATTA", d.id, f"duvar dış hattın dışına taşıyor (pay {d4_pay:.0f} mm)"))
        duvarlar = {d.id: d for d in kat.duvarlar}
        # boşluk duvar+kolon gövdesinin içinde (köşedeki pencere kolona dayanır; kolon da taşıyıcı gövdedir)
        duvar_birlesim = unary_union([shapely_e(d.prizma.taban) for d in kat.duvarlar] + [shapely_e(k.prizma.taban) for k in kat.kolonlar]) if kat.duvarlar else None
        for b in kat.bosluklar:
            dv = duvarlar.get(b.duvar_id)
            if dv is None or duvar_birlesim is None:
                ihl.append(Ihlal("D3_BOSLUK_DUVARDA", b.id, f"duvar {b.duvar_id} yok"))
                continue
            # boşluk DUVARLARIN içinde: derzden bölünmüş gövdeler (G4d) tek duvar gibi sayılır → birleşimle örtüşme
            oran = float(duvar_birlesim.intersection(shapely_e(b.prizma.taban)).area) / max(alan(b.prizma.taban), 1e-9)
            z_icinde = dv.prizma.z0 - HASSASIYET_MM <= b.prizma.z0 and b.prizma.ust <= dv.prizma.ust + HASSASIYET_MM
            if oran < ortusme_bosluk or not z_icinde:
                ihl.append(Ihlal("D3_BOSLUK_DUVARDA", b.id, f"boşluk duvar içinde değil (örtüşme {oran:.2f}, z {z_icinde})", oran))
    for alt, ust in zip(bina.katlar, bina.katlar[1:]):
        for k in ust.kolonlar:
            en_iyi = max((kesisim_alani(k.prizma.taban, a.prizma.taban) for a in alt.kolonlar), default=0.0)
            oran = en_iyi / max(alan(k.prizma.taban), 1e-9)
            if oran < ortusme_kolon:
                ek = "" if alt.kirisler else " (kiriş modelde yok — S4)"
                ihl.append(Ihlal("D2_KOLON_SUREKLI", k.id, f"alt katta taşıyan kolon yok (örtüşme {oran:.2f}){ek}", oran))
        # D2 YUKARI ("kolonlar devam etmeli"): kademe BEYAN edilmediyse alt kattaki her
        # kolonun üstünde kolon olmalı; yoksa ya okuma eksiktir ya kademe — ikisi de ÇELİŞKİ (ÖLÇÜLDÜ proje B K1: 6/12 kolon, batı
        # açıklığı okunmamış; proje C K1: 7/23). Kademe beyanıyla (kademe: True) bu kural susar.
        if bina.kademe is not True:
            for a in alt.kolonlar:
                en_iyi = max((kesisim_alani(a.prizma.taban, k.prizma.taban) for k in ust.kolonlar), default=0.0)
                oran = en_iyi / max(alan(a.prizma.taban), 1e-9)
                if oran < ortusme_kolon:
                    ihl.append(Ihlal("D2_KOLON_SUREKLI_YUKARI", a.id, f"kat {ust.no}'de devam eden kolon yok (örtüşme {oran:.2f}); kademe beyanı yok", oran))
    return ihl


def kabul(bina: Bina) -> bool:
    return not kontrol(bina)
