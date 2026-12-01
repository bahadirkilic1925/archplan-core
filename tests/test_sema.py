import pytest
from pydantic import ValidationError
from bina.sema import (Meta, Nokta2, Nokta3, Cokgen, Prizma, Duvar, Kolon, Bosluk,
                       Kat, CatiYuzeyi, Cati, Bina)

M = Meta(kaynak="sentetik", guven="DOGRULANDI")


def kare(a=1000.0):
    return Cokgen(dis=[Nokta2(x=0, y=0), Nokta2(x=a, y=0), Nokta2(x=a, y=a), Nokta2(x=0, y=a)])


def test_nokta_yuvarlanir():
    n = Nokta2(x=1.26, y=-0.04)
    assert n.x == 1.3 and n.y == 0.0


def test_llm_oneri_dogrulanamaz():
    with pytest.raises(ValidationError):
        Meta(kaynak="llm:oneri", guven="DOGRULANDI")
    Meta(kaynak="llm:oneri", guven="TAHMIN")  # serbest


def test_cokgen_en_az_uc_kose():
    with pytest.raises(ValidationError):
        Cokgen(dis=[Nokta2(x=0, y=0), Nokta2(x=1, y=1)])


def test_cokgen_kapanis_noktasi_tekrarlanmaz():
    with pytest.raises(ValidationError):
        Cokgen(dis=[Nokta2(x=0, y=0), Nokta2(x=1, y=0), Nokta2(x=1, y=1), Nokta2(x=0, y=0)])


def test_prizma_ust_ve_pozitif_yukseklik():
    p = Prizma(taban=kare(), z0=100.0, yukseklik=2800.0)
    assert p.ust == 2900.0
    with pytest.raises(ValidationError):
        Prizma(taban=kare(), z0=0.0, yukseklik=0.0)


def test_cati_yuzeyi_duzlemsel_olmali():
    duz = CatiYuzeyi(id="c1", koseler=[Nokta3(x=0, y=0, z=0), Nokta3(x=1000, y=0, z=0),
                                        Nokta3(x=1000, y=1000, z=500), Nokta3(x=0, y=1000, z=500)], meta=M)
    assert len(duz.koseler) == 4
    with pytest.raises(ValidationError):
        CatiYuzeyi(id="c2", koseler=[Nokta3(x=0, y=0, z=0), Nokta3(x=1000, y=0, z=0),
                                      Nokta3(x=1000, y=1000, z=500), Nokta3(x=0, y=1000, z=900)], meta=M)


def test_bina_kat_kotlari_artan():
    k0 = Kat(no=0, ad="ZEMİN", kot=0.0, yukseklik=2800.0, dis_hat=kare(10000), meta=M)
    k1 = Kat(no=1, ad="1. KAT", kot=2800.0, yukseklik=2800.0, dis_hat=kare(10000), meta=M)
    b = Bina(ad="T", katlar=[k0, k1], meta=M)
    assert b.ir_surum == "3.0" and b.birim == "mm" and b.kat(1).ad == "1. KAT"
    with pytest.raises(ValidationError):
        Bina(ad="T", katlar=[k1, k0], meta=M)
    with pytest.raises(ValidationError):
        Bina(ad="T", katlar=[k0, Kat(no=1, ad="x", kot=0.0, yukseklik=2800.0, dis_hat=kare(), meta=M)], meta=M)


def test_json_gidis_donus():
    k0 = Kat(no=0, ad="ZEMİN", kot=0.0, yukseklik=2800.0, dis_hat=kare(10000),
             duvarlar=[Duvar(id="k0-duvar-0", prizma=Prizma(taban=kare(200), z0=0.0, yukseklik=2800.0), kalinlik=200.0, meta=M)],
             kolonlar=[Kolon(id="k0-kolon-0", prizma=Prizma(taban=kare(300), z0=0.0, yukseklik=2800.0), meta=M)],
             bosluklar=[Bosluk(id="k0-kapi-0", tur="kapi", duvar_id="k0-duvar-0",
                               prizma=Prizma(taban=kare(200), z0=0.0, yukseklik=2100.0), meta=M)], meta=M)
    b = Bina(ad="T", katlar=[k0], meta=M)
    s = b.model_dump_json()
    assert Bina.model_validate_json(s) == b
