import pytest

from bina.geometri.cokgen import alan, icinde, kesisim_alani
from dogrula.sentetik.uretici import Parametre, dis_hat, uret


def test_dis_hat_alanlari():
    assert alan(dis_hat(Parametre(sekil="dikdortgen", govde=(18000, 8000)))) == 18000 * 8000
    assert alan(dis_hat(Parametre(sekil="T", govde=(18000, 8000), kanat=(10000, 4000)))) == 18000 * 8000 + 10000 * 4000
    assert alan(dis_hat(Parametre(sekil="L", govde=(18000, 8000), kanat=(6000, 4000)))) == 18000 * 8000 + 6000 * 4000
    assert alan(dis_hat(Parametre(sekil="U", govde=(18000, 8000), kanat=(4000, 4000)))) == 18000 * 8000 + 2 * 4000 * 4000


def test_T_kose_sayisi_ve_kat_yapisi():
    b = uret(Parametre(sekil="T", govde=(18000, 8000), kanat=(10000, 4000), kat_sayisi=2))
    assert len(b.katlar) == 2 and len(b.kat(0).dis_hat.dis) == 8
    assert b.kat(1).kot == 2800.0
    assert len(b.kat(0).duvarlar) == 8 and len(b.kat(0).kolonlar) == 8
    assert all(d.prizma.z0 == 0.0 and d.prizma.ust == 2800.0 for d in b.kat(0).duvarlar)
    assert all(k.prizma.z0 == 2800.0 for k in b.kat(1).kolonlar)


@pytest.mark.parametrize("sekil,kanat", [("T", (10000, 4000)), ("L", (6000, 4000)), ("U", (4000, 4000)), ("dikdortgen", (0, 0))])
def test_kolonlar_ve_duvarlar_dis_hat_icinde(sekil, kanat):
    b = uret(Parametre(sekil=sekil, govde=(18000, 8000), kanat=kanat, kat_sayisi=1))
    k = b.kat(0)
    for o in k.kolonlar + k.duvarlar:
        assert icinde(o.prizma.taban, k.dis_hat, pay=0.1), o.id


def test_bosluklar_duvarin_icinde():
    b = uret(Parametre(sekil="T", govde=(18000, 8000), kanat=(10000, 4000), kat_sayisi=1))
    k = b.kat(0)
    duvarlar = {d.id: d for d in k.duvarlar}
    assert any(bo.tur == "kapi" for bo in k.bosluklar)
    for bo in k.bosluklar:
        d = duvarlar[bo.duvar_id]
        assert kesisim_alani(bo.prizma.taban, d.prizma.taban) == pytest.approx(alan(bo.prizma.taban), rel=1e-6)
        assert d.prizma.z0 <= bo.prizma.z0 and bo.prizma.ust <= d.prizma.ust


def test_kademe_ust_kati_kucultur():
    b = uret(Parametre(sekil="dikdortgen", govde=(10000, 10000), kat_sayisi=2, kademe=1000.0))
    assert alan(b.kat(1).dis_hat) == 8000 * 8000
    assert alan(b.kat(0).dis_hat) == 10000 * 10000


def test_pencere_denizlik_ve_boyut():
    b = uret(Parametre(sekil="dikdortgen", govde=(10000, 10000), kat_sayisi=1, pencere=(1200.0, 1400.0, 900.0)))
    p = [x for x in b.kat(0).bosluklar if x.tur == "pencere"]
    assert len(p) == 4
    assert all(x.prizma.z0 == 900.0 and x.prizma.yukseklik == 1400.0 for x in p)
