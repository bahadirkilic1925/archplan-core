import ezdxf

from turet.dxf_cikti import Cizim


def test_dikdortgen_cm_yazilir(tmp_path):
    c = Cizim()
    c.katman("DUVAR", 30, 7)
    c.katman("kot", 9, 7)
    c.dikdortgen(0.0, 0.0, 250.0, 2800.0, "DUVAR")
    c.yazi("±0.00", -1900.0, 0.0, 180.0, "kot")
    c.cizgi(0.0, 0.0, 10000.0, 0.0, "DUVAR")
    y = tmp_path / "k.dxf"
    c.kaydet(y)
    assert c.sayim == {"DUVAR": 2, "kot": 1}
    doc = ezdxf.readfile(str(y))  # test okur
    assert doc.header["$INSUNITS"] == 5 and doc.header["$LWDISPLAY"] == 1
    pl = [e for e in doc.modelspace().query("LWPOLYLINE") if e.dxf.layer == "DUVAR"]
    assert len(pl) == 1 and pl[0].closed and len(pl[0]) == 4
    xs = [p[0] for p in pl[0].get_points("xy")]
    ys = [p[1] for p in pl[0].get_points("xy")]
    assert max(xs) == 25.0 and max(ys) == 280.0
    assert doc.layers.get("DUVAR").dxf.lineweight == 30 and doc.layers.get("DUVAR").color == 7
    t = list(doc.modelspace().query("TEXT"))
    assert t[0].dxf.text == "±0.00" and round(t[0].dxf.insert.x, 3) == -190.0
