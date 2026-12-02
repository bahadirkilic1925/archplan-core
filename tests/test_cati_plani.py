import ezdxf
import pytest

from bina.geometri.prizma import Hat
from bina.sema import Nokta2
from dogrula.sentetik.uretici import Parametre
from tests.test_kesit_cati import catili
from turet.cati_plani import cati_plani_dxf, cati_plani_ogeleri
from turet.stil import katman as _katman
from turet.stil import yukle
from turet.stil import yukle as _yukle

S = yukle()
HAT_A = {"A": Hat(a=Nokta2(x=9000, y=-3000), b=Nokta2(x=9000, y=15000))}


def test_T_cati_plani_kenar_turleri_ve_dxf(tmp_path):
    b, bi = catili(Parametre(sekil="T", govde=(18000, 8000), kanat=(10000, 4000), kat_sayisi=2))
    og, bilgi = cati_plani_ogeleri(b, S, HAT_A)
    assert bilgi["dere"] == 2                       # T: kanat–gövde iki içbükey köşe
    assert bilgi["mahya"] == 3                      # gövde 2 parça + kanat
    assert bilgi["kalca"] == 8                      # 6 dışbükey köşe kalçası + 2 iç geçiş kenarı
    assert bilgi["mahya_kotu"] == pytest.approx(bi["mahya_kotu"], abs=0.1)
    assert bilgi["sacak_kotu"] == pytest.approx(5600.0, abs=0.1)
    oluk = [o for o in og if o.katman == "oluk"]
    assert len(oluk) == 1 and oluk[0].kapali and len(oluk[0].noktalar) == 8
    assert bilgi["ok"] == len(b.cati.yuzeyler) and any(m.startswith("%33") for m, *_ in bilgi["yazilar"])
    assert any(o.katman == "kesit_hat" for o in og)
    y = tmp_path / "CATI_PLANI.dxf"
    cati_plani_dxf(b, S, y, HAT_A)
    doc = ezdxf.readfile(str(y))
    ms = doc.modelspace()
    assert len([e for e in ms.query("LINE") if e.dxf.layer == _katman(_yukle(), "cati_plani", "dere")[0]]) == 2
    assert len([e for e in ms.query("LWPOLYLINE") if e.dxf.layer == _katman(_yukle(), "cati_plani", "oluk")[0]]) == 1
    assert len([e for e in ms.query("LWPOLYLINE") if e.dxf.layer == _katman(_yukle(), "cati_plani", "dis_hat")[0]]) == 1
    assert any("mahya" in t.dxf.text for t in ms.query("TEXT"))
    assert doc.header["$INSUNITS"] == 5


def test_dikdortgen_egim_oku_asagi_bakar():
    b, bi = catili(Parametre(sekil="dikdortgen", govde=(18000, 8000), kat_sayisi=2))
    og, bilgi = cati_plani_ogeleri(b, S)
    assert bilgi["dere"] == 0 and bilgi["mahya"] == 1 and bilgi["kalca"] == 4
    oklar = [o for o in og if o.kimlik.startswith("ok-")]
    yonler = sorted(round((o.noktalar[1][1] - o.noktalar[0][1]) / 1000.0) for o in oklar)
    assert yonler == [-1, 0, 0, 1]                  # güney −y, kuzey +y, doğu/batı ±x
