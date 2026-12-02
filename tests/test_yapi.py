import pytest

from algi.a1.yapi import cati_kur, cati_parametreleri, doseme_kiris
from bina.sema import Cokgen, Nokta2
from dogrula.sentetik.uretici import Parametre, uret


def test_cati_parametreleri_beyan_ve_varsayilan():
    egim, sacak, tip, meta, s = cati_parametreleri({"cati_egimi": 40, "sacak_genisligi": 0.6, "cati_tipi": "kırma"})
    assert (egim, sacak, tip, meta.guven) == (40.0, 600.0, "kırma", "DOGRULANDI") and s == []
    egim2, sacak2, tip2, meta2, s2 = cati_parametreleri({})
    assert (egim2, sacak2, meta2.guven) == (33.0, 775.0, "TAHMIN") and {x.ne for x in s2} == {"çatı eğimi", "saçak genişliği"}
    _, _, _, _, s3 = cati_parametreleri({"cati_egimi": 60})
    assert any(x.ne == "çatı eğimi aralık dışı" for x in s3)


def test_doseme_kiris_sentetik():
    b = uret(Parametre(sekil="T", govde=(18000, 8000), kanat=(10000, 4000), kat_sayisi=2))
    k0, k1 = b.kat(0), b.kat(1)
    d0, r0 = doseme_kiris(k0, 120.0, 500.0, en_ust=False)
    d1, r1 = doseme_kiris(k1, 120.0, 500.0, en_ust=True)
    assert len(d0) == 1 and d0[0].prizma.z0 == -120.0 and d0[0].prizma.ust == 0.0
    assert len(d1) == 2 and d1[1].prizma.ust == 5600.0 and d1[1].prizma.z0 == 5480.0
    assert len(r0) == 8 and r0[0].prizma.ust == 2800.0 - 120.0 and r0[0].prizma.yukseklik == 500.0


def test_cati_kur_T_ve_kademe():
    b = uret(Parametre(sekil="T", govde=(18000, 8000), kanat=(10000, 4000), kat_sayisi=2))
    egim, sacak, tip, meta, _ = cati_parametreleri({"cati_egimi": 33, "sacak_genisligi": 0.775})
    cati, s, bilgi = cati_kur(b.katlar, egim, sacak, meta)
    assert cati is not None and bilgi["yuzey"] >= 7 and bilgi["teras"] == 0
    assert bilgi["mahya_kotu"] == pytest.approx(5600.0 + 0.33 * (5000.0 + 775.0), abs=0.5)  # kanat 10 m: en yüksek mahya
    assert all(y.koseler[0].z >= 5600.0 for y in cati.yuzeyler)
    b2 = uret(Parametre(sekil="dikdortgen", govde=(12000, 10000), kat_sayisi=2, kademe=1000.0))
    cati2, s2, bilgi2 = cati_kur(b2.katlar, egim, sacak, meta)
    assert bilgi2["teras"] >= 1 and any(x.ne == "teras" for x in s2)
    teras = [y for y in cati2.yuzeyler if y.id.startswith("teras")]
    assert teras and all(k.z == 2800.0 for k in teras[0].koseler)


def test_kat_tabani_paylas_eksik_kolonlu_kat_referans_tabani_alir():
    from algi.a1.yapi import kat_tabani_paylas
    from bina.geometri.cokgen import alan
    b = uret(Parametre(sekil="dikdortgen", govde=(18000, 8000), kat_sayisi=2))
    k1 = b.katlar[1]
    k1.kolonlar = k1.kolonlar[2:]                                           # üst katın batı kolonları okunmamış
    k1.dis_hat = Cokgen(dis=[Nokta2(x=9000, y=0), Nokta2(x=18000, y=0), Nokta2(x=18000, y=8000), Nokta2(x=9000, y=8000)])   # yarım taban
    sorular, bilgi = kat_tabani_paylas(b.katlar, None, 0.5)
    assert bilgi["referans"] == 0 and bilgi["degisen"][0][0] == 1 and bilgi["degisen"][0][1] == 2
    assert alan(k1.dis_hat) == alan(b.katlar[0].dis_hat) and k1.meta.guven == "CELISKI"
    assert any(s.ne == "kolon sürekliliği / kademe" for s in sorular)
    # kademe beyanı varsa dokunulmaz
    b2 = uret(Parametre(sekil="dikdortgen", govde=(18000, 8000), kat_sayisi=2))
    b2.katlar[1].kolonlar = b2.katlar[1].kolonlar[2:]
    a0 = alan(b2.katlar[1].dis_hat)
    s2, bi2 = kat_tabani_paylas(b2.katlar, True, 0.5)
    assert s2 == [] and bi2["degisen"] == [] and alan(b2.katlar[1].dis_hat) == a0


def _kat_parapet_senaryosu(ad="BALKON", guven="DOGRULANDI", kalinlik=150.0):
    """10×8 m dikdörtgen kat. Ön (y=0) duvarın 0–4 m parçası `kalinlik` kalınlığında ve `ad` mahaline bitişik;
    4–10 m parçası 200 mm ve SALON'a bitişik. Bir de iç duvar (y=4000)."""
    from bina.sema import Duvar, Kat, Mahal, Meta, Prizma
    def kutu(x0, y0, x1, y1):
        return Cokgen(dis=[Nokta2(x=x0, y=y0), Nokta2(x=x1, y=y0), Nokta2(x=x1, y=y1), Nokta2(x=x0, y=y1)])
    def duvar(id_, x0, y0, x1, y1, kal):
        pr = Prizma(taban=kutu(x0, y0, x1, y1), z0=0.0, yukseklik=2800.0)
        return Duvar(id=id_, prizma=pr, kaba_prizma=pr, kalinlik=kal, meta=Meta(kaynak="cizili", guven="DOGRULANDI"))
    meta = Meta(kaynak="cizili", guven="DOGRULANDI")
    kat = Kat(no=0, ad="ZEMİN", kot=0.0, yukseklik=2800.0, dis_hat=kutu(0, 0, 10000, 8000), meta=meta,
              duvarlar=[duvar("on-balkon", 0, 0, 4000, kalinlik, kalinlik), duvar("on-salon", 4000, 0, 10000, 200, 200.0),
                        duvar("ic", 0, 4000, 10000, 4200, 200.0)],
              mahaller=[Mahal(id="B1", ad=ad, sinir=kutu(0, kalinlik, 4000, 2000), meta=Meta(kaynak="cizili", guven=guven)),
                        Mahal(id="S1", ad="SALON", sinir=kutu(4000, 200, 10000, 4000), meta=meta)])
    return kat


def test_parapet_balkon_mahalinin_dis_duvari_parapet_olur():
    from algi.a1.yapi import parapetleri_isaretle
    kat = _kat_parapet_senaryosu()
    sorular, bilgi = parapetleri_isaretle(kat)
    d = {x.id: x for x in kat.duvarlar}
    assert d["on-balkon"].rol == "parapet" and d["on-balkon"].prizma.yukseklik == 1100.0 and d["on-balkon"].kaba_prizma.yukseklik == 1100.0
    assert d["on-balkon"].meta.guven == "TAHMIN" and any("parapet" in k for k in d["on-balkon"].meta.kanit)
    assert d["on-salon"].rol == "duvar" and d["on-salon"].prizma.yukseklik == 2800.0
    assert d["ic"].rol == "duvar"
    assert bilgi["parapet"] == 1 and bilgi["aday"] == 0
    assert [s.ne for s in sorular] == ["parapet yüksekliği"]


def test_parapet_adsiz_bolgenin_ince_dis_duvari_aday_ve_soru():
    from algi.a1.yapi import parapetleri_isaretle
    kat = _kat_parapet_senaryosu(ad="ODA 1", guven="TAHMIN", kalinlik=150.0)
    sorular, bilgi = parapetleri_isaretle(kat)
    d = {x.id: x for x in kat.duvarlar}
    assert d["on-balkon"].rol == "parapet" and d["on-balkon"].prizma.yukseklik == 1100.0
    assert bilgi["aday"] == 1 and any(s.ne == "balkon mu" for s in sorular)


def test_parapet_kalin_duvar_ve_adli_oda_dokunulmaz():
    from algi.a1.yapi import parapetleri_isaretle
    kat = _kat_parapet_senaryosu(ad="ODA 1", guven="TAHMIN", kalinlik=250.0)   # kalın → aday değil
    sorular, bilgi = parapetleri_isaretle(kat)
    assert all(x.rol == "duvar" and x.prizma.yukseklik == 2800.0 for x in kat.duvarlar) and sorular == [] and bilgi["parapet"] == 0
    kat2 = _kat_parapet_senaryosu(ad="YATAK ODASI", guven="DOGRULANDI", kalinlik=150.0)   # adı belli oda → ince de olsa duvar
    s2, b2 = parapetleri_isaretle(kat2)
    assert all(x.rol == "duvar" for x in kat2.duvarlar) and b2["parapet"] == 0 and b2["aday"] == 0


def test_parapete_kiris_konmaz():
    from algi.a1.yapi import parapetleri_isaretle
    kat = _kat_parapet_senaryosu()
    parapetleri_isaretle(kat)
    _, kir = doseme_kiris(kat, 120.0, 500.0, en_ust=False)
    assert {k.id.split("-")[-1] for k in kir} == {"salon", "ic"}   # kiriş kimliği duvar kimliğinin son parçasından


def test_parapet_iki_balkonu_birden_sinirlayan_duvar():
    """Tek parapet iki balkonun önünden geçer: her balkonla paylaşım < %50 ama toplam ≥ %50 → parapet (ÖLÇÜLDÜ gerçek projede K1.G018)."""
    from algi.a1.yapi import parapetleri_isaretle
    from bina.sema import Mahal, Meta
    kat = _kat_parapet_senaryosu(ad="BALKON", kalinlik=100.0)
    def kutu(x0, y0, x1, y1):
        return Cokgen(dis=[Nokta2(x=x0, y=y0), Nokta2(x=x1, y=y0), Nokta2(x=x1, y=y1), Nokta2(x=x0, y=y1)])
    meta = Meta(kaynak="cizili", guven="DOGRULANDI")
    kat.mahaller = [Mahal(id="B1", ad="BALKON", sinir=kutu(0, 100, 1800, 2000), meta=meta),
                    Mahal(id="B2", ad="BALKON", sinir=kutu(2200, 100, 4000, 2000), meta=meta),
                    Mahal(id="S1", ad="SALON", sinir=kutu(4000, 200, 10000, 4000), meta=meta)]
    sorular, bilgi = parapetleri_isaretle(kat)
    d = {x.id: x for x in kat.duvarlar}
    assert d["on-balkon"].rol == "parapet" and bilgi["parapet"] == 1 and d["on-salon"].rol == "duvar"
