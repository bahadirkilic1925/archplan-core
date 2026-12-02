import pytest

from bina.geometri.cokgen import alan, birlesim, icinde, kesisim_alani, ofset, shapely_den, shapely_e
from bina.sema import Cokgen, Nokta2


def P(*xy):
    return Cokgen(dis=[Nokta2(x=x, y=y) for x, y in xy])


def test_T_alani():
    t = P((0, 0), (18000, 0), (18000, 8000), (14000, 8000), (14000, 12000), (4000, 12000), (4000, 8000), (0, 8000))
    assert alan(t) == pytest.approx(18000 * 8000 + 10000 * 4000)


def test_gidis_donus_kose_sayisi():
    t = P((0, 0), (18000, 0), (18000, 8000), (14000, 8000), (14000, 12000), (4000, 12000), (4000, 8000), (0, 8000))
    g = shapely_den(shapely_e(t))
    assert len(g.dis) == 8 and alan(g) == alan(t)


def test_birlesim_iki_dikdortgen_T_verir():
    govde = P((0, 0), (18000, 0), (18000, 8000), (0, 8000))
    kanat = P((4000, 8000), (14000, 8000), (14000, 12000), (4000, 12000))
    b = birlesim([govde, kanat])
    assert len(b) == 1 and alan(b[0]) == pytest.approx(18000 * 8000 + 10000 * 4000)
    assert len(b[0].dis) == 8


def test_ofset_ice_200():
    k = P((0, 0), (10000, 0), (10000, 10000), (0, 10000))
    i = ofset(k, -200.0)
    assert alan(i) == pytest.approx(9600 * 9600)
    assert len(i.dis) == 4


def test_kesisim_ve_icinde():
    a = P((0, 0), (1000, 0), (1000, 1000), (0, 1000))
    b = P((500, 500), (1500, 500), (1500, 1500), (500, 1500))
    assert kesisim_alani(a, b) == pytest.approx(500 * 500)
    assert icinde(P((100, 100), (900, 100), (900, 900), (100, 900)), a)
    assert not icinde(b, a)
    assert icinde(P((0, 0), (1000.05, 0), (1000.05, 1000), (0, 1000)), a, pay=0.1)
