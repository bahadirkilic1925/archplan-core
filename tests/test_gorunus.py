import ezdxf

from dogrula.sentetik.uretici import Parametre, uret
from turet.gorunus import gorunus_dxf, gorunus_hat, gorunus_ogeleri
from turet.stil import katman as _katman
from turet.stil import yukle
from turet.stil import yukle as _yukle

S = yukle()


def T():
    return uret(Parametre(sekil="T", govde=(18000, 8000), kanat=(10000, 4000), kat_sayisi=2))


def test_hatlar_binaya_bakar():
    b = T()
    from bina.sema import Nokta2
    for yon in ("on", "arka", "sag", "sol"):
        h = gorunus_hat(b, yon)
        assert h.taraf(Nokta2(x=9000, y=4000)) > 0, yon


def test_T_arka_kademe_ve_dogramalar():
    b = T()
    og, bilgi = gorunus_ogeleri(b, "arka", S)
    assert bilgi["kutle"] >= 1
    assert bilgi["arkada"] >= 2                       # gövdenin kanat dışındaki iki yan parçası (4 m geride)
    assert all(o.katman not in ("uzak", "kutle_uzak") for o in og)   # 4000 mm = uzak eşiği, aşmıyor
    assert any(o.katman == "kutle_arkada" for o in og)
    assert bilgi["dograma"] == 2                      # kanat üst duvar penceresi × 2 kat
    assert bilgi["dograma_arkada"] == 4               # gövde üst duvarının kanat dışındaki pencereleri (2 × 2 kat)
    assert bilgi["dograma_ortulu"] == 3               # gövde ALT duvarının 2 penceresi + kapı: binanın öbür yüzünde, örtülü (ölçüldü)


def test_T_on_kanat_gorunmez():
    b = T()
    og, bilgi = gorunus_ogeleri(b, "on", S)
    assert bilgi["arkada"] == 0 and bilgi["dograma_ortulu"] >= 2   # kanat gövdenin arkasında
    assert bilgi["dograma"] == 3                      # alt duvar penceresi × 2 kat + kapı


def test_dikdortgen_on():
    b = uret(Parametre(sekil="dikdortgen", govde=(10000, 10000), kat_sayisi=2))
    og, bilgi = gorunus_ogeleri(b, "on", S)
    assert bilgi["kutle"] == 1 and bilgi["arkada"] == 0 and bilgi["dograma"] == 3
    k = [o for o in og if o.katman == "kutle"][0]
    us = [p[0] for p in k.cokgen]
    zs = [p[1] for p in k.cokgen]
    assert max(us) - min(us) == 10000.0 and max(zs) == 5600.0 and min(zs) == 0.0


def test_gorunus_dxf(tmp_path):
    b = T()
    y = tmp_path / "GORUNUS_ARKA.dxf"
    bilgi = gorunus_dxf(b, "arka", S, y)
    doc = ezdxf.readfile(str(y))
    msp = doc.modelspace()
    dusey = [e for e in msp.query("LINE") if e.dxf.layer == _katman(_yukle(), "gorunus", "kutle")[0] and abs(e.dxf.start.x - e.dxf.end.x) < 1e-6]
    assert len(dusey) >= 2
    assert len([e for e in msp.query("LWPOLYLINE") if e.dxf.layer == _katman(_yukle(), "gorunus", "dograma")[0]]) == bilgi["dograma"]
    assert any(t.dxf.text == "±0.00" for t in msp.query("TEXT"))
