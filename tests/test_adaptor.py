import pytest
from algi.a1.adaptor import cevir, proje_oku
from bina.degismez import kontrol


def eski_sozluk(kot=1.0, oteleme=(0.0, 0.0), kat_no=0, bosluk_h=220.0):
    g = {"kimlik": "K0.G000", "kalinlik_cm": 25.0, "govde_cm": 20.0, "katman_cm": [2.5, 20.0, 2.5], "aci": 0.0, "cizgiler": [[0, 0, 1000, 0], [0, 25, 1000, 25]]}
    g2 = {"kimlik": "K0.G001", "kalinlik_cm": 25.0, "govde_cm": 20.0, "katman_cm": [2.5, 20.0, 2.5], "aci": 90.0, "cizgiler": [[0, 0, 0, 800], [25, 0, 25, 800]]}
    g3 = {"kimlik": "K0.G002", "kalinlik_cm": 25.0, "govde_cm": 20.0, "katman_cm": [2.5, 20.0, 2.5], "aci": 0.0, "cizgiler": [[0, 775, 1000, 775], [0, 800, 1000, 800]]}
    g4 = {"kimlik": "K0.G003", "kalinlik_cm": 25.0, "govde_cm": 20.0, "katman_cm": [2.5, 20.0, 2.5], "aci": 90.0, "cizgiler": [[975, 0, 975, 800], [1000, 0, 1000, 800]]}
    kat = {"kat_no": kat_no, "kimlik_on": "K0", "pafta_adi": "ZEMİN KAT PLANI", "kot_m": {"deger": kot}, "yukseklik_m": {"deger": 2.8},
           "oteleme": {"deger": list(oteleme) if oteleme else None}, "duvar_govde": [g, g2, g3, g4],
           "kolon": [{"kimlik": "K0.KL00", "merkez": [15.0, 15.0], "kisa_cm": 30.0, "uzun_cm": 30.0, "aci": 0.0}],
           "bosluk": [{"kimlik": "K0.BS000", "genislik_cm": 90.0, "orta": [500.0, 12.5], "aci": 0.0, "yon": [1, 0], "tur": {"deger": "dograma"},
                       "yukseklik_cm": {"deger": bosluk_h}, "denizlik_cm": {"deger": None}, "dograma_cinsi": {"deger": "kapi"}}],
           "bolge": [{"kimlik": "K0.B00", "sinir": [[25, 25], [975, 25], [975, 775], [25, 775]], "delikler": None, "ad": {"deger": "SALON"}}],
           "merdiven_kova": []}
    return {"birim_metre": 100.0, "kat": [kat], "pafta": [{"ad": {"deger": "ZEMİN KAT PLANI"}, "kat_no": {"deger": kat_no}, "kutu": [-300, -300, 1300, 1100]}]}


def test_basit_sozluk_modele_doner():
    b, sorular = cevir(eski_sozluk(), ad="t")
    assert b is not None and len(b.katlar) == 1
    k = b.kat(0)
    assert k.kot == 1000.0 and k.yukseklik == 2800.0 and len(k.duvarlar) == 4 and len(k.kolonlar) == 1 and len(k.bosluklar) == 1 and len(k.mahaller) == 1
    assert k.bosluklar[0].tur == "kapi" and k.bosluklar[0].duvar_id == "kat0-duvar-K0.G000"
    assert len(k.dis_hat.dis) == 4 and k.pafta_kutu is not None
    assert [s for s in sorular if s.ne == "yükseklik"] == []
    assert kontrol(b) == []


def test_bosluk_yuksekligi_yoksa_soru_ve_modelde_yok():
    b, sorular = cevir(eski_sozluk(bosluk_h=None), ad="t")
    assert b is not None and b.kat(0).bosluklar == [] and any(s.ne == "yükseklik" and "K0.BS000" in s.nerede for s in sorular)


def test_kot_yoksa_proje_yaml_sonra_soru():
    d = eski_sozluk(kot=None)
    b, s = cevir(d, proje={"kat_yuksekligi": 2.8, "subasman": 1.0}, ad="t")
    assert b is not None and b.kat(0).kot == 1000.0
    # kat yüksekliği sözlükte var (2.8), subasman yok → GEÇİCİ zemin=0, ÇELİŞKİ işaretli, soru (kural 3)
    b2, s2 = cevir(d, proje=None, ad="t")
    assert b2 is not None and b2.kat(0).meta.guven == "CELISKI" and any(x.ne == "subasman" for x in s2)
    # yükseklik de yoksa model kurulamaz
    d2 = eski_sozluk(kot=None)
    d2["kat"][0]["yukseklik_m"] = {"deger": None}
    b3, s3 = cevir(d2, proje=None, ad="t")
    assert b3 is None and any(x.ne == "kat kotu" for x in s3)


def test_kat_kotlari_beyani_oncelikli():
    d = eski_sozluk(kot=None)
    b, s = cevir(d, proje={"kat_yuksekligi": 2.8, "subasman": 1.0, "kat_kotlari": {0: 1.5, 1: 4.3}}, ad="t")
    assert b is not None and b.kat(0).kot == 1500.0 and b.kat(0).yukseklik == 2800.0


def test_subasman_yoksa_gecici_isaretli_ve_soru():
    d = eski_sozluk(kot=None)
    b, s = cevir(d, proje={"kat_yuksekligi": 2.8}, ad="t")
    assert b is not None and b.kat(0).kot == 0.0 and b.kat(0).meta.guven == "CELISKI"
    assert any(x.ne == "subasman" for x in s)


def test_oteleme_yoksa_model_yok():
    b, s = cevir(eski_sozluk(oteleme=None), ad="t")
    assert b is None and any(x.ne == "kat ötelemesi" for x in s)

