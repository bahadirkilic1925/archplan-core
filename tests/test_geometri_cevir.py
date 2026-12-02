import pytest

from algi.a1.geometri_cevir import Cerceve, bolge_mahal, bosluk_prizma, govde_prizma, kolon_prizma, kova_prizma
from bina.geometri.cokgen import alan, shapely_e

C = Cerceve(olcek_mm=10.0, oteleme=(-100.0, 0.0))  # cm → mm, 1 m sola ötele


def test_cerceve_oteleme_ve_olcek():
    n = C.nokta(5031.3, 3518.1)
    assert (n.x, n.y) == (49313.0, 35181.0)


def test_govde_prizma_yatay_duvar():
    g = {"kimlik": "K0.G000", "kalinlik_cm": 25.0, "govde_cm": 20.0, "katman_cm": [2.5, 20.0, 2.5], "aci": 0.0,
         "cizgiler": [[100, 100, 400, 100], [100, 102.5, 400, 102.5], [100, 122.5, 400, 122.5], [100, 125, 400, 125]]}
    sivali, kaba = govde_prizma(g, C, z0=1000.0, yuk=2800.0)
    assert alan(sivali.taban) == pytest.approx(3000 * 250)
    assert alan(kaba.taban) == pytest.approx((3000 - 50) * 200)  # kalınlıkta 2×25, uzunlukta iki uç 25 (köşe sıvası)
    assert sivali.z0 == 1000.0 and sivali.ust == 3800.0
    xs = [p.x for p in sivali.taban.dis]
    assert min(xs) == 0.0 and max(xs) == 3000.0
    kx = [p.x for p in kaba.taban.dis]
    assert min(kx) == 25.0 and max(kx) == 2975.0


def test_tek_yanli_siva_katman_sirasiyla():
    # katman [20, 2.5], açı 90° → t=(0,1), n=(−1,0), v=−x: v0 tarafı x=122.5 (gövde), v1 tarafı x=100 (sıva 2.5)
    g = {"kimlik": "g", "kalinlik_cm": 22.5, "govde_cm": 20.0, "katman_cm": [20.0, 2.5], "aci": 90.0,
         "cizgiler": [[100, 0, 100, 500], [122.5, 0, 122.5, 500]]}
    s, k = govde_prizma(g, Cerceve(10.0, (0, 0)), 0.0, 2800.0)
    kx = [p.x for p in k.taban.dis]
    assert min(kx) == 1025.0 and max(kx) == 1225.0   # sıva x 1000–1025 tarafında (ÖLÇÜLDÜ gerçek projede G005: dış yüz)
    ky = [p.y for p in k.taban.dis]
    assert min(ky) == 25.0 and max(ky) == 4975.0      # uzunluk iki uçtan sıva kadar (köşe)


def test_govde_prizma_egik_duvar_45():
    g = {"kimlik": "g", "kalinlik_cm": 20.0, "govde_cm": 20.0, "katman_cm": [0, 20.0, 0], "aci": 45.0,
         "cizgiler": [[0, 0, 300, 300], [-14.142, 14.142, 285.858, 314.142]]}
    s, k = govde_prizma(g, Cerceve(10.0, (0, 0)), 0.0, 2800.0)
    assert alan(s.taban) == pytest.approx(300 * 2 ** 0.5 * 10 * 200, rel=1e-3)
    assert alan(k.taban) == pytest.approx(alan(s.taban))


def test_kolon_prizma():
    k = {"kimlik": "K0.KL00", "merkez": [200.0, 100.0], "kisa_cm": 30.0, "uzun_cm": 60.0, "aci": 90.0}
    p = kolon_prizma(k, Cerceve(10.0, (0, 0)), 0.0, 2800.0)
    assert alan(p.taban) == pytest.approx(300 * 600)
    ys = [q.y for q in p.taban.dis]
    assert max(ys) - min(ys) == pytest.approx(600.0)


def test_bosluk_prizma_en_yakin_govde():
    g = {"kimlik": "K0.G000", "kalinlik_cm": 25.0, "govde_cm": 20.0, "katman_cm": [2.5, 20.0, 2.5], "aci": 0.0,
         "cizgiler": [[100, 100, 400, 100], [100, 125, 400, 125]]}
    s, _ = govde_prizma(g, Cerceve(10.0, (0, 0)), 0.0, 2800.0)
    b = {"kimlik": "K0.BS000", "genislik_cm": 100.0, "orta": [250.0, 112.5], "aci": 0.0, "yon": [1.0, 0.0],
         "yukseklik_cm": {"deger": 220.0}, "denizlik_cm": {"deger": None}, "dograma_cinsi": {"deger": "kapi"}}
    p, did = bosluk_prizma(b, [("K0.G000", s)], Cerceve(10.0, (0, 0)), 0.0)
    assert p is not None
    assert did == "K0.G000" and alan(p.taban) == pytest.approx(1000 * 250) and p.z0 == 0.0 and p.yukseklik == 2200.0
    assert shapely_e(s.taban).buffer(0.1).covers(shapely_e(p.taban))


def test_bosluk_yuksekligi_yoksa_none():
    b = {"kimlik": "x", "genislik_cm": 100.0, "orta": [0, 0], "aci": 0.0, "yon": [1, 0],
         "yukseklik_cm": {"deger": None}, "denizlik_cm": {"deger": None}}
    assert bosluk_prizma(b, [], Cerceve(10.0, (0, 0)), 0.0) == (None, "yukseklik")


def test_bosluk_uzak_duvara_yansitilmaz():
    g = {"kimlik": "K0.G000", "kalinlik_cm": 25.0, "govde_cm": 20.0, "katman_cm": [2.5, 20.0, 2.5], "aci": 0.0,
         "cizgiler": [[100, 100, 400, 100], [100, 125, 400, 125]]}
    s, _ = govde_prizma(g, Cerceve(10.0, (0, 0)), 0.0, 2800.0)
    b = {"kimlik": "x", "genislik_cm": 100.0, "orta": [250.0, 500.0], "aci": 0.0, "yon": [1, 0],  # 3,9 m uzakta
         "yukseklik_cm": {"deger": 220.0}, "denizlik_cm": {"deger": None}}
    assert bosluk_prizma(b, [("K0.G000", s)], Cerceve(10.0, (0, 0)), 0.0) == (None, "duvar")


def test_bolge_ve_kova():
    bo = {"kimlik": "K0.B00", "sinir": [[0, 0], [400, 0], [400, 300], [0, 300]], "delikler": None, "ad": {"deger": "SALON"}}
    m = bolge_mahal(bo, Cerceve(10.0, (0, 0)))
    assert m.ad == "SALON" and alan(m.sinir) == pytest.approx(4000 * 3000)
    kv = {"kimlik": "K0.MV00", "sinir": [[0, 0], [300, 0], [300, 400], [0, 400]]}
    p = kova_prizma(kv, Cerceve(10.0, (0, 0)), 0.0, 2800.0)
    assert alan(p.taban) == pytest.approx(3000 * 4000)
