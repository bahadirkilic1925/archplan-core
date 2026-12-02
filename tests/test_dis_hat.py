import pytest

from algi.a1.dis_hat import dis_hat, yaml_oku
from bina.geometri.cokgen import alan
from bina.sema import Cokgen, Nokta2
from dogrula.sentetik.uretici import Parametre, uret


def P(*xy):
    return Cokgen(dis=[Nokta2(x=x, y=y) for x, y in xy])


def test_yaml_okunur():
    y = yaml_oku()
    assert y["dis_hat"]["kapatma_mm"] == 100.0 and y["ortusme_kolon"] == 0.5


def test_sentetik_T_duvarlarindan_8_kose():
    b = uret(Parametre(sekil="T", govde=(18000, 8000), kanat=(10000, 4000), kat_sayisi=1))
    k = b.kat(0)
    c, r = dis_hat([d.prizma.taban for d in k.duvarlar] + [ko.prizma.taban for ko in k.kolonlar], 100.0, 15.0)
    # mahal verilmedi: duvar halkasının içi DELİK kalır (1); dış hat deliği atar ve 8 köşeyi verir
    assert c is not None and len(c.dis) == 8 and r.delik == 1
    assert alan(c) == pytest.approx(alan(k.dis_hat), rel=1e-6)
    c2, r2 = dis_hat([d.prizma.taban for d in k.duvarlar] + [ko.prizma.taban for ko in k.kolonlar] + [m.sinir for m in k.mahaller], 100.0, 15.0)
    assert len(c2.dis) == 8 and (r2.delik == 0 or not k.mahaller)  # mahal varsa iç dolar


def test_150mm_bosluk_kapanir():
    sol = P((0, 0), (4925, 0), (4925, 200), (0, 200))
    sag = P((5075, 0), (10000, 0), (10000, 200), (5075, 200))  # 150 mm boşluk
    ust = P((0, 200), (200, 200), (200, 5000), (0, 5000))
    sagd = P((9800, 200), (10000, 200), (10000, 5000), (9800, 5000))
    tavan = P((0, 4800), (10000, 4800), (10000, 5000), (0, 5000))
    c, r = dis_hat([sol, sag, ust, sagd, tavan], 100.0, 15.0)
    assert c is not None and r.parca == 1 and alan(c) == pytest.approx(10000 * 5000, rel=0.01)
    assert len(c.dis) == 4


def test_250mm_bosluk_kapanmaz_ic_dolmaz():
    sol = P((0, 0), (4875, 0), (4875, 200), (0, 200))
    sag = P((5125, 0), (10000, 0), (10000, 200), (5125, 200))  # 250 mm boşluk
    ust = P((0, 200), (200, 200), (200, 5000), (0, 5000))
    sagd = P((9800, 200), (10000, 200), (10000, 5000), (9800, 5000))
    tavan = P((0, 4800), (10000, 4800), (10000, 5000), (0, 5000))
    c, r = dis_hat([sol, sag, ust, sagd, tavan], 100.0, 15.0)
    # halka açık: dış halka yine binanın çevresini sarar (U biçimi) — delik oluşmaz, alan tam dikdörtgen değildir
    assert c is not None and r.delik == 0
    assert alan(c) < 0.9 * 10000 * 5000


def test_bos_girdi():
    c, r = dis_hat([], 100.0, 15.0)
    assert c is None and r.parca == 0
