import ezdxf

from dogrula.sentetik.dxf_yaz import KATMANLAR_VARSAYILAN, dxf_yaz
from dogrula.sentetik.uretici import Parametre, uret


def test_dxf_yazilir_ve_sayilar_tutar(tmp_path):
    b = uret(Parametre(sekil="T", govde=(18000, 8000), kanat=(10000, 4000), kat_sayisi=2))
    yol = tmp_path / "t.dxf"
    sayim = dxf_yaz(b, yol)
    assert yol.exists()
    doc = ezdxf.readfile(str(yol))  # test okur; üretim kodu okumaz
    msp = doc.modelspace()
    duvar = [e for e in msp if e.dxf.layer == "DUVAR"]
    kolon = [e for e in msp if e.dxf.layer == "KOLON"]
    yazi = [e for e in msp.query("TEXT") if e.dxf.layer == "YAZI"]
    assert len(duvar) == 16 == sayim["DUVAR"] and len(kolon) == 16 == sayim["KOLON"]
    assert any("ZEMİN KAT PLANI" in t.dxf.text for t in yazi)
    assert any(t.dxf.text.startswith("K") and "/" in t.dxf.text for t in yazi)


def test_birim_metre_cm(tmp_path):
    b = uret(Parametre(sekil="dikdortgen", govde=(10000, 10000), kat_sayisi=1))
    yol = tmp_path / "d.dxf"
    dxf_yaz(b, yol, birim_metre=100.0)
    doc = ezdxf.readfile(str(yol))
    xs = [v[0] for e in doc.modelspace().query("LWPOLYLINE") if e.dxf.layer == "DUVAR" for v in e.get_points("xy")]
    assert max(xs) == 1000.0


def test_katman_adlari_degistirilebilir(tmp_path):
    b = uret(Parametre(sekil="dikdortgen", govde=(10000, 10000), kat_sayisi=1))
    yol = tmp_path / "k.dxf"
    k = dict(KATMANLAR_VARSAYILAN, duvar="A-WALL", kolon="S-COLS")
    sayim = dxf_yaz(b, yol, katmanlar=k)
    assert sayim["A-WALL"] == 4 and sayim["S-COLS"] == 4
