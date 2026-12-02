import ifcopenshell
import ifcopenshell.geom
import numpy as np
import pytest

from algi.a1.yapi import cati_kur, cati_parametreleri, doseme_kiris
from bina.geometri.cokgen import alan
from bina.ifc_disa import dogrula, ifc_yaz
from dogrula.sentetik.uretici import Parametre, uret


def _tam(p):
    b = uret(p)
    for k in b.katlar:
        dos, kir = doseme_kiris(k, 120.0, 500.0, en_ust=(k.no == max(x.no for x in b.katlar)))
        k.dosemeler.extend(dos)
        k.kirisler.extend(kir)
    egim, sacak, _, meta, _ = cati_parametreleri({"cati_egimi": 33, "sacak_genisligi": 0.775})
    cati, _, _ = cati_kur(b.katlar, egim, sacak, meta)
    return b.model_copy(update={"cati": cati})


def test_T_ifc_sayimlar_gecerlilik_ve_hacim(tmp_path):
    b = _tam(Parametre(sekil="T", govde=(18000, 8000), kanat=(10000, 4000), kat_sayisi=2, mahal_sayisi=3))
    y = tmp_path / "bina.ifc"
    s = ifc_yaz(b, y)
    assert s["kat"] == 2 and s["duvar"] == sum(len(k.duvarlar) for k in b.katlar)
    assert s["bosluk"] == sum(len(k.bosluklar) for k in b.katlar) and s["kapi"] + s["pencere"] == s["bosluk"]
    assert s["mahal"] == 6 and s["cati_yuzey"] == len(b.cati.yuzeyler) and s["doseme"] == 3
    f = ifcopenshell.open(str(y))
    assert f.schema == "IFC4X3"
    assert len(f.by_type("IfcWall")) == s["duvar"] and len(f.by_type("IfcRelVoidsElement")) == s["bosluk"]
    assert len(f.by_type("IfcRelFillsElement")) == s["kapi"] + s["pencere"]
    d = dogrula(y)
    assert d["hata"] == 0, d["hata_ornek"]
    assert d["ucgenlenen"] == d["urun"] and d["bos"] == []
    # hacim (boşluksuz öğe: döşeme) = taban alanı × kalınlık, proje biriminde (mm³); duvar dünya z'si = kat kotu + yükseklik
    ayar = ifcopenshell.geom.settings()
    ayar.set("convert-back-units", True)
    ayar.set("use-world-coords", True)
    d0 = b.katlar[0].dosemeler[0]
    e = [x for x in f.by_type("IfcSlab") if x.Name == d0.id][0]
    sh = ifcopenshell.geom.create_shape(ayar, e)
    v = np.array(sh.geometry.verts).reshape(-1, 3)
    fc = np.array(sh.geometry.faces).reshape(-1, 3)
    hacim = abs(sum(np.dot(v[a], np.cross(v[b_], v[c])) for a, b_, c in fc)) / 6.0
    assert hacim == pytest.approx(alan(d0.prizma.taban) * d0.prizma.yukseklik, rel=1e-6)
    w1 = b.kat(1).duvarlar[0]
    pr = w1.kaba_prizma or w1.prizma
    e = [x for x in f.by_type("IfcWall") if x.Name == w1.id][0]
    v = np.array(ifcopenshell.geom.create_shape(ayar, e).geometry.verts).reshape(-1, 3)
    assert v[:, 2].min() == pytest.approx(pr.z0, abs=0.01) and v[:, 2].max() == pytest.approx(pr.z0 + pr.yukseklik, abs=0.01)
    # pset
    ps = [p for p in f.by_type("IfcPropertySet") if p.Name == "Pset_BinaModeli"]
    assert len(ps) >= s["duvar"] + s["kat"]


def test_cati_yuzeyi_kotu_ifc_de(tmp_path):
    b = _tam(Parametre(sekil="dikdortgen", govde=(18000, 8000), kat_sayisi=1))
    y = tmp_path / "d.ifc"
    ifc_yaz(b, y)
    f = ifcopenshell.open(str(y))
    z = max(float(p[2]) for pl in f.by_type("IfcCartesianPointList3D") for p in pl.CoordList)
    assert z == pytest.approx(2800.0 + 0.33 * (4000.0 + 775.0), abs=0.5)
