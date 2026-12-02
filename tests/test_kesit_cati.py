import ezdxf
import pytest

from algi.a1.yapi import cati_kur, cati_parametreleri, doseme_kiris
from bina.geometri.prizma import Hat
from bina.sema import Nokta2
from dogrula.sentetik.uretici import Parametre, uret
from turet.gorunus import gorunus_dxf, gorunus_ogeleri
from turet.kesit import kesit_dxf, kesit_ogeleri
from turet.stil import katman as _katman
from turet.stil import yukle
from turet.stil import yukle as _yukle

S = yukle()


def catili(p: Parametre):
    b = uret(p)
    for k in b.katlar:
        dos, kir = doseme_kiris(k, 120.0, 500.0, en_ust=(k.no == max(x.no for x in b.katlar)))
        k.dosemeler.extend(dos)
        k.kirisler.extend(kir)
    egim, sacak, tip, meta, _ = cati_parametreleri({"cati_egimi": 33, "sacak_genisligi": 0.775})
    cati, s, bilgi = cati_kur(b.katlar, egim, sacak, meta)
    return b.model_copy(update={"cati": cati}), bilgi


def test_dikdortgen_kesit_cati_profili_ve_doseme_kiris():
    b, bi = catili(Parametre(sekil="dikdortgen", govde=(18000, 8000), kat_sayisi=2))
    hat = Hat(a=Nokta2(x=4000, y=-2000), b=Nokta2(x=4000, y=10000))  # kısa kenara dik, pencere ortasından geçmez
    og, bilgi = kesit_ogeleri(b, hat, S)
    cati = [o for o in og if o.katman == "cati_kesit"]
    assert bilgi["cati_kesilen_yuzey"] == 2 and len(cati) == 2            # iki eğik yüzey
    tepe = max(max(p[1] for p in o.cokgen) for o in cati)
    assert tepe == pytest.approx(bi["mahya_kotu"], abs=0.2) == pytest.approx(5600.0 + 0.33 * (4000.0 + 775.0), abs=0.5)
    sacak = min(min(p[1] for p in o.cokgen) for o in cati)
    assert sacak == pytest.approx(5600.0, abs=0.2)
    assert any("mahya" in m for m, *_ in bilgi["yazilar"])
    dos = [o for o in og if o.katman == "doseme"]
    kir = [o for o in og if o.katman == "kesilen_kiris"]
    assert len(dos) == 3                                                    # zemin (−120..0), kat1 (2680..2800), tavan (5480..5600)
    assert len(kir) == 4                                                    # hat 2 duvarı kesiyor × 2 kat
    assert all(max(p[1] for p in o.cokgen) - min(p[1] for p in o.cokgen) == pytest.approx(500.0) for o in kir)


def test_T_kesit_arkada_cati_ve_dxf(tmp_path):
    b, bi = catili(Parametre(sekil="T", govde=(18000, 8000), kanat=(10000, 4000), kat_sayisi=2))
    hat = Hat(a=Nokta2(x=2000, y=14000), b=Nokta2(x=2000, y=-2000))  # bakış sol taraf = +x: kanat çatısı ARKADA görünür
    og, bilgi = kesit_ogeleri(b, hat, S)
    assert bilgi["cati_kesilen_yuzey"] >= 2 and bilgi["cati_arkada"] >= 1
    y = tmp_path / "KESIT_A-A.dxf"
    kesit_dxf(b, hat, "A", S, y)
    doc = ezdxf.readfile(str(y))
    assert len([e for e in doc.modelspace().query("LWPOLYLINE") if e.dxf.layer == _katman(_yukle(), "kesit", "cati_kesit")[0]]) >= 2
    assert any("mahya" in t.dxf.text for t in doc.modelspace().query("TEXT"))


def test_gorunus_cati_silueti(tmp_path):
    b, bi = catili(Parametre(sekil="dikdortgen", govde=(18000, 8000), kat_sayisi=2))
    og, bilgi = gorunus_ogeleri(b, "on", S)
    assert bilgi["cati"] == 1 and bilgi["mahya_kotu"] == pytest.approx(bi["mahya_kotu"], abs=0.2)
    c = [o for o in og if o.katman == "cati"][0]
    assert max(p[1] for p in c.cokgen) == pytest.approx(bi["mahya_kotu"], abs=0.2)
    assert min(p[1] for p in c.cokgen) == pytest.approx(5600.0, abs=0.2)
    assert any(o.katman == "oluk" for o in og)
    y = tmp_path / "GORUNUS_ON.dxf"
    gorunus_dxf(b, "on", S, y)
    doc = ezdxf.readfile(str(y))
    assert len([e for e in doc.modelspace().query("LWPOLYLINE") if e.dxf.layer == _katman(_yukle(), "gorunus", "cati")[0]]) == 1
    assert len([e for e in doc.modelspace().query("LWPOLYLINE") if e.dxf.layer == _katman(_yukle(), "gorunus", "oluk")[0]]) == 1
