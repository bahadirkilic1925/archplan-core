import pytest
from bina.sema import Nokta2, Cokgen, Prizma, Meta, Duvar, Kolon, Kat, Bina
from bina.geometri.prizma import Hat, Dikdortgen2, kesit, izdusum, kesit_bina

M = Meta(kaynak="sentetik", guven="DOGRULANDI")


def P(*xy):
    return Cokgen(dis=[Nokta2(x=x, y=y) for x, y in xy])


def test_hat_parametre_ve_taraf():
    h = Hat(a=Nokta2(x=0, y=0), b=Nokta2(x=10000, y=0))
    assert h.uzunluk == 10000.0
    assert h.u(Nokta2(x=2500, y=777)) == 2500.0
    assert h.taraf(Nokta2(x=0, y=100)) > 0 and h.taraf(Nokta2(x=0, y=-100)) < 0


def test_tek_duvar_kesiti():
    duvar = Prizma(taban=P((1000, 0), (1200, 0), (1200, 5000), (1000, 5000)), z0=0.0, yukseklik=2800.0)
    h = Hat(a=Nokta2(x=0, y=2500), b=Nokta2(x=10000, y=2500))
    assert kesit(duvar, h) == [Dikdortgen2(u0=1000.0, u1=1200.0, z0=0.0, z1=2800.0)]


def test_hat_degmezse_bos():
    duvar = Prizma(taban=P((1000, 0), (1200, 0), (1200, 5000), (1000, 5000)), z0=0.0, yukseklik=2800.0)
    assert kesit(duvar, Hat(a=Nokta2(x=0, y=6000), b=Nokta2(x=10000, y=6000))) == []


def test_T_cokgen_kesiti():
    t = Prizma(taban=P((0, 0), (18000, 0), (18000, 8000), (14000, 8000), (14000, 12000),
                       (4000, 12000), (4000, 8000), (0, 8000)), z0=0.0, yukseklik=2800.0)
    orta = Hat(a=Nokta2(x=9000, y=-1000), b=Nokta2(x=9000, y=13000))
    assert kesit(t, orta) == [Dikdortgen2(u0=1000.0, u1=13000.0, z0=0.0, z1=2800.0)]
    yan = Hat(a=Nokta2(x=2000, y=-1000), b=Nokta2(x=2000, y=13000))
    assert kesit(t, yan) == [Dikdortgen2(u0=1000.0, u1=9000.0, z0=0.0, z1=2800.0)]


def test_delikli_taban_iki_parca():
    halka = Cokgen(dis=[Nokta2(x=0, y=0), Nokta2(x=10000, y=0), Nokta2(x=10000, y=10000), Nokta2(x=0, y=10000)],
                   delikler=[[Nokta2(x=200, y=200), Nokta2(x=9800, y=200), Nokta2(x=9800, y=9800), Nokta2(x=200, y=9800)]])
    p = Prizma(taban=halka, z0=0.0, yukseklik=2800.0)
    h = Hat(a=Nokta2(x=-1000, y=5000), b=Nokta2(x=11000, y=5000))
    assert kesit(p, h) == [Dikdortgen2(u0=1000.0, u1=1200.0, z0=0.0, z1=2800.0),
                           Dikdortgen2(u0=10800.0, u1=11000.0, z0=0.0, z1=2800.0)]


def test_izdusum_silueti():
    kolon = Prizma(taban=P((3000, 4000), (3300, 4000), (3300, 4300), (3000, 4300)), z0=2800.0, yukseklik=2800.0)
    h = Hat(a=Nokta2(x=0, y=0), b=Nokta2(x=10000, y=0))
    assert izdusum(kolon, h) == Dikdortgen2(u0=3000.0, u1=3300.0, z0=2800.0, z1=5600.0)


def test_kesit_bina_kesilen_ve_arkada():
    duvar_kes = Duvar(id="k0-duvar-0", prizma=Prizma(taban=P((1000, 0), (1200, 0), (1200, 5000), (1000, 5000)), z0=0.0, yukseklik=2800.0), kalinlik=200.0, meta=M)
    kolon_arka = Kolon(id="k0-kolon-0", prizma=Prizma(taban=P((5000, 4000), (5300, 4000), (5300, 4300), (5000, 4300)), z0=0.0, yukseklik=2800.0), meta=M)
    kolon_on = Kolon(id="k0-kolon-1", prizma=Prizma(taban=P((7000, 500), (7300, 500), (7300, 800), (7000, 800)), z0=0.0, yukseklik=2800.0), meta=M)
    kat = Kat(no=0, ad="ZEMİN", kot=0.0, yukseklik=2800.0, dis_hat=P((0, 0), (10000, 0), (10000, 5000), (0, 5000)),
              duvarlar=[duvar_kes], kolonlar=[kolon_arka, kolon_on], meta=M)
    b = Bina(ad="t", katlar=[kat], meta=M)
    h = Hat(a=Nokta2(x=0, y=2500), b=Nokta2(x=10000, y=2500))  # bakış +y (sol)
    parcalar = kesit_bina(b, h)
    ids = {(p.eleman_id, p.kesilen) for p in parcalar}
    assert ("k0-duvar-0", True) in ids
    assert ("k0-kolon-0", False) in ids
    assert ("k0-kolon-1", False) not in ids
    assert all(p.kat_no == 0 for p in parcalar)
