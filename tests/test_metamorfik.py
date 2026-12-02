import math

from hypothesis import given, settings
from hypothesis import strategies as st

from bina.geometri.cokgen import alan
from bina.geometri.prizma import Hat, kesit_bina
from bina.sema import Nokta2
from dogrula.metamorfik import aynala, dondur, genislikler, hat_donustur, otele
from dogrula.sentetik.uretici import Parametre, uret


def T():
    return uret(Parametre(sekil="T", govde=(18000, 8000), kanat=(10000, 4000), kat_sayisi=2))


def hat_orta():
    return Hat(a=Nokta2(x=9000, y=-1000), b=Nokta2(x=9000, y=13000))


def test_90_derece_donus_kesit_genislikleri_ayni():
    b = T(); h = hat_orta()
    once = genislikler(kesit_bina(b, h))
    f = lambda x, y: (-y, x)  # 90° CCW
    sonra = genislikler(kesit_bina(dondur(b, 90.0), hat_donustur(h, f)))
    assert once == sonra


def test_aynalama_alan_ve_sayilar_degismez():
    b = T(); a = aynala(b, "x")
    assert alan(a.kat(0).dis_hat) == alan(b.kat(0).dis_hat)
    assert len(a.kat(0).duvarlar) == len(b.kat(0).duvarlar)
    assert [k.kot for k in a.katlar] == [k.kot for k in b.katlar]


@settings(max_examples=50, deadline=None)
@given(dx=st.floats(-50000, 50000), dy=st.floats(-50000, 50000))
def test_oteleme_kesit_genislikleri_ayni(dx, dy):
    b = T(); h = hat_orta()
    once = genislikler(kesit_bina(b, h))
    sonra = genislikler(kesit_bina(otele(b, dx, dy), hat_donustur(h, lambda x, y: (x + dx, y + dy))))
    assert len(once) == len(sonra)
    for (i0, g0, z00, z10), (i1, g1, z01, z11) in zip(once, sonra):
        assert i0 == i1 and abs(g0 - g1) <= 0.11 and z00 == z01 and z10 == z11


@settings(max_examples=30, deadline=None)
@given(derece=st.floats(1, 359))
def test_keyfi_donus_genislikler_0_3_mm_icinde(derece):
    b = T(); h = hat_orta()
    once = genislikler(kesit_bina(b, h))
    r = math.radians(derece)
    f = lambda x, y: (x * math.cos(r) - y * math.sin(r), x * math.sin(r) + y * math.cos(r))
    sonra = genislikler(kesit_bina(dondur(b, derece), hat_donustur(h, f)))
    assert len(once) == len(sonra)
    for (i0, g0, _, _), (i1, g1, _, _) in zip(once, sonra):
        assert i0 == i1 and abs(g0 - g1) <= 0.3, (i0, g0, g1)
