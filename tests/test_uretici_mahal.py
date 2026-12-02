import ezdxf

from bina.geometri.cokgen import alan, icinde
from dogrula.sentetik.dxf_yaz import dxf_yaz
from dogrula.sentetik.uretici import Parametre, uret


def test_mahaller_ic_hatti_doldurur():
    b = uret(Parametre(sekil="T", govde=(18000, 8000), kanat=(10000, 4000), kat_sayisi=1, mahal_sayisi=3))
    k = b.kat(0)
    assert len(k.mahaller) == 3 and k.mahaller[0].ad == "SALON"
    assert all(icinde(m.sinir, k.dis_hat, pay=0.1) for m in k.mahaller)
    ic = alan(k.dis_hat) - sum(alan(d.prizma.taban) for d in k.duvarlar)
    assert abs(sum(alan(m.sinir) for m in k.mahaller) - ic) / ic < 0.05


def test_dxf_mahal_yazisi(tmp_path):
    b = uret(Parametre(sekil="dikdortgen", govde=(10000, 8000), kat_sayisi=1, mahal_sayisi=2))
    y = tmp_path / "m.dxf"
    dxf_yaz(b, y)
    t = [e.dxf.text for e in ezdxf.readfile(str(y)).modelspace().query("TEXT")]
    assert "SALON" in t and any(x.endswith("m²") for x in t)
