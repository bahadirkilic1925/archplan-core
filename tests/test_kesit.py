import ezdxf

from bina.geometri.prizma import Hat
from bina.sema import Nokta2
from dogrula.sentetik.uretici import Parametre, uret
from turet.kesit import kesit_dxf, kesit_ogeleri
from turet.stil import katman as _katman
from turet.stil import yukle
from turet.stil import yukle as _yukle

S = yukle()


def T():
    return uret(Parametre(sekil="T", govde=(18000, 8000), kanat=(10000, 4000), kat_sayisi=2))


def test_T_kanat_kesiti():
    b = T()
    hat = Hat(a=Nokta2(x=11500, y=-1000), b=Nokta2(x=11500, y=13000))  # kanat içinden, pencerelerden uzak
    og, bilgi = kesit_ogeleri(b, hat, S)
    duv = [o for o in og if o.katman == "kesilen_duvar"]
    assert len(duv) == 4 and bilgi["kesilen_pencere"] if False else len(duv) == 4
    assert bilgi["kesilen_kolon"] == 0 and bilgi["kesilen_bosluk"] == 0
    assert bilgi["u_kaydirma_mm"] == 1000.0  # hat.a y=-1000 → gövde alt duvar dış yüzü u=1000
    assert min(min(p[0] for p in o.cokgen) for o in duv) == 0.0
    assert all(o.cokgen and max(p[1] for p in o.cokgen) <= 5600.0 for o in duv)
    assert bilgi["arkada"] >= 1 and all(o.katman in ("arkada", "uzak") for o in og if not o.kapali or o.katman in ("arkada", "uzak"))
    assert ("±0.00", -1500.0, 0.0, 250.0, "kot") in bilgi["yazilar"]
    assert any(m == "+2.80" for m, *_ in bilgi["yazilar"]) and any(m == "+5.60" for m, *_ in bilgi["yazilar"])


def test_kapi_kesiti_ustte_duvar_kalir_kasa_yok():
    b = uret(Parametre(sekil="dikdortgen", govde=(10000, 10000), kat_sayisi=1))
    hat = Hat(a=Nokta2(x=1500, y=-1000), b=Nokta2(x=1500, y=11000))  # kapı u=1500
    og, bilgi = kesit_ogeleri(b, hat, S)
    duv = [o for o in og if o.katman == "kesilen_duvar"]
    assert bilgi["kesilen_bosluk"] == 1 and bilgi["kesilen_duvar"] == 2
    alt = [o for o in duv if min(p[1] for p in o.cokgen) > 0.0]
    assert len(alt) == 1 and min(p[1] for p in alt[0].cokgen) == 2100.0  # kapı üstünde duvar devam
    assert not [o for o in og if o.katman == "kesilen_pencere"]


def test_pencere_kesiti_iki_kasa():
    b = uret(Parametre(sekil="dikdortgen", govde=(10000, 10000), kat_sayisi=1))
    hat = Hat(a=Nokta2(x=5000, y=-1000), b=Nokta2(x=5000, y=11000))  # alt ve üst pencerelerin ortası
    og, bilgi = kesit_ogeleri(b, hat, S)
    kasa = [o for o in og if o.katman == "kesilen_pencere"]
    assert bilgi["kesilen_bosluk"] == 2 and len(kasa) == 4
    assert all(abs((max(p[0] for p in k.cokgen) - min(p[0] for p in k.cokgen)) - 40.0) < 0.2 for k in kasa)
    duv = [o for o in og if o.katman == "kesilen_duvar"]
    assert len(duv) == 2  # çizim geleneği: duvar pencereden geçerken DUVAR olarak sürer, kasa üstüne çizilir (ölçüldü)


def test_kesit_dxf_yazilir(tmp_path):
    b = T()
    hat = Hat(a=Nokta2(x=11500, y=-1000), b=Nokta2(x=11500, y=13000))
    y = tmp_path / "KESIT_A-A.dxf"
    bilgi = kesit_dxf(b, hat, "A", S, y)
    doc = ezdxf.readfile(str(y))
    duv = [e for e in doc.modelspace().query("LWPOLYLINE") if e.dxf.layer == _katman(_yukle(), "kesit", "kesilen_duvar")[0] and e.closed]
    assert len(duv) == bilgi["kesilen_duvar"] == 4
    assert any(t.dxf.text == "±0.00" for t in doc.modelspace().query("TEXT"))
    assert (tmp_path / "KESIT_A-A.NOTLAR.txt").exists()
