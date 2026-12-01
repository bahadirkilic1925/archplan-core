from bina.sema import Nokta2, Cokgen, Bina
from bina.degismez import kontrol, _kurallar
from dogrula.sentetik.uretici import Parametre, uret


def test_sabitler_yamldan():
    k = _kurallar()
    assert k["ortusme_kolon"] == 0.5 and k["ortusme_bosluk"] == 0.99


def _kutu(x0, y0, x1, y1):
    return Cokgen(dis=[Nokta2(x=x0, y=y0), Nokta2(x=x1, y=y0), Nokta2(x=x1, y=y1), Nokta2(x=x0, y=y1)]).model_dump()


def test_D7_dis_hat_pafta_kutusunu_kesmez():
    b = uret(Parametre(sekil="dikdortgen", govde=(10000, 10000), kat_sayisi=1))
    d = b.model_dump()
    d["katlar"][0]["pafta_kutu"] = _kutu(-1000, -1000, 9000, 11000)
    assert any(i.kod == "D7_DISHAT_PAFTADA" for i in kontrol(Bina.model_validate(d)))
    d["katlar"][0]["pafta_kutu"] = _kutu(-1000, -1000, 11000, 11000)
    assert not any(i.kod == "D7_DISHAT_PAFTADA" for i in kontrol(Bina.model_validate(d)))
