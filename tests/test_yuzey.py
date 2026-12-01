from bina.sema import Nokta2, Nokta3, CatiYuzeyi, Meta
from bina.geometri.prizma import Hat
from bina.geometri.yuzey import Segment2, kesit_yuzey, izdusum_yuzey

M = Meta(kaynak="sentetik", guven="DOGRULANDI")


def Y(*xyz):
    return CatiYuzeyi(id="y", koseler=[Nokta3(x=x, y=y, z=z) for x, y, z in xyz], meta=M)


def test_yatay_yuzey_yatay_segment():
    y = Y((0, 0, 5600), (10000, 0, 5600), (10000, 6000, 5600), (0, 6000, 5600))
    h = Hat(a=Nokta2(x=-1000, y=3000), b=Nokta2(x=11000, y=3000))
    assert kesit_yuzey(y, h) == [Segment2(u0=1000.0, z0=5600.0, u1=11000.0, z1=5600.0)]


def test_egik_yuzey_kotu_dogru():
    y = Y((0, 0, 5600), (10000, 0, 5600), (10000, 6000, 8000), (0, 6000, 8000))
    h = Hat(a=Nokta2(x=5000, y=-1000), b=Nokta2(x=5000, y=7000))
    assert kesit_yuzey(y, h) == [Segment2(u0=1000.0, z0=5600.0, u1=7000.0, z1=8000.0)]
    hx = Hat(a=Nokta2(x=-1000, y=1500), b=Nokta2(x=11000, y=1500))
    assert kesit_yuzey(y, hx) == [Segment2(u0=1000.0, z0=6200.0, u1=11000.0, z1=6200.0)]


def test_degmeyen_hat_bos():
    y = Y((0, 0, 5600), (10000, 0, 5600), (10000, 6000, 8000), (0, 6000, 8000))
    assert kesit_yuzey(y, Hat(a=Nokta2(x=-1000, y=9000), b=Nokta2(x=11000, y=9000))) == []


def test_izdusum_kose_listesi():
    y = Y((0, 0, 5600), (10000, 0, 5600), (10000, 6000, 8000), (0, 6000, 8000))
    h = Hat(a=Nokta2(x=0, y=0), b=Nokta2(x=10000, y=0))
    assert izdusum_yuzey(y, h) == [(0.0, 5600.0), (10000.0, 5600.0), (10000.0, 8000.0), (0.0, 8000.0)]
