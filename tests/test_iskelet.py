import pytest
from bina.sema import Nokta2, Cokgen
from bina.geometri.cokgen import alan, ofset
from bina.geometri.iskelet import cati_yuzeyleri
from dogrula.sentetik.uretici import Parametre, dis_hat


def _yuzey_alan(y):
    from shapely.geometry import Polygon
    return Polygon([(k.x, k.y) for k in y.koseler]).area


def test_dikdortgen_kirma_cati():
    d = dis_hat(Parametre(sekil="dikdortgen", govde=(18000, 8000)))
    y, b = cati_yuzeyleri(d, 775.0, 33.0, 6600.0)
    assert b.yuzey == 4 and b.dusen == 0
    assert b.mahya_uzunluk_mm == pytest.approx(10000.0, abs=0.1)          # a − b (saçak her iki yana eşit)
    assert b.mahya_kotu == pytest.approx(6600.0 + 0.33 * (4000.0 + 775.0), abs=0.1)
    assert sum(_yuzey_alan(x) for x in y) == pytest.approx(alan(ofset(d, 775.0)), rel=1e-6)
    turler = [k[0] for k in b.kenarlar]
    assert turler.count("mahya") == 1 and turler.count("kalca") == 4 and turler.count("dere") == 0 and turler.count("sacak") == 4


def test_T_dereler():
    d = dis_hat(Parametre(sekil="T", govde=(18000, 8000), kanat=(10000, 4000)))
    y, b = cati_yuzeyleri(d, 775.0, 33.0, 6600.0)
    assert b.dusen == 0 and b.yuzey >= 7   # 8 kenar; eşdüzlemli komşu bölgeler birleşebilir (alan korunur)
    turler = [k[0] for k in b.kenarlar]
    assert turler.count("dere") == 2
    assert sum(_yuzey_alan(x) for x in y) == pytest.approx(alan(ofset(d, 775.0)), rel=1e-6)
    # kanat 10 m geniş (gövde 8 m derin): en yüksek mahya KANATTAN: 0,33 × (5000 + 775); kanat mahyası y=5000'de gövde çatısına biner (türetildi)
    assert b.mahya_kotu == pytest.approx(6600.0 + 0.33 * (5000.0 + 775.0), abs=0.5)
    # gövde mahyası kanat altında KESİLİR (kanat çatısı daha yüksek, güney yüzeyi oraya uzanır): 4000–8000 · 10000–14000 + kanat 5000–7000
    mahyalar = [k for k in b.kenarlar if k[0] == "mahya"]
    assert len(mahyalar) == 3 and b.mahya_uzunluk_mm == pytest.approx(10000.0, abs=0.5)


def test_dar_kanat_T_govde_mahyasi_kesintisiz():
    d = dis_hat(Parametre(sekil="T", govde=(18000, 8000), kanat=(4000, 3000)))
    y, b = cati_yuzeyleri(d, 775.0, 33.0, 6600.0)
    assert b.dusen == 0
    mahyalar = [k for k in b.kenarlar if k[0] == "mahya"]
    assert len(mahyalar) == 2 and b.mahya_uzunluk_mm == pytest.approx(10000.0 + 3000.0, abs=0.5)   # gövde 4000–14000 + kanat 6000–9000
    assert b.mahya_kotu == pytest.approx(6600.0 + 0.33 * (4000.0 + 775.0), abs=0.5)


def test_L_ve_U():
    for sekil, kanat, dere in (("L", (6000, 4000), 1), ("U", (4000, 4000), 2)):
        d = dis_hat(Parametre(sekil=sekil, govde=(18000, 8000), kanat=kanat))
        y, b = cati_yuzeyleri(d, 500.0, 40.0, 5600.0)
        assert b.dusen == 0 and [k[0] for k in b.kenarlar].count("dere") == dere, sekil


def test_sacak_sifir_ve_duz_yuzey_kotu():
    d = dis_hat(Parametre(sekil="dikdortgen", govde=(10000, 10000)))
    y, b = cati_yuzeyleri(d, 0.0, 30.0, 2800.0)
    assert b.yuzey == 4 and b.mahya_kotu == pytest.approx(2800.0 + 0.30 * 5000.0, abs=0.5)  # çökme anı bisection ±0,2 mm
    assert all(min(k.z for k in x.koseler) == 2800.0 for x in y)


@pytest.mark.parametrize("p,sacak", [
    (Parametre(sekil="dikdortgen", govde=(18000, 8000)), 775.0),
    (Parametre(sekil="T", govde=(18000, 8000), kanat=(10000, 4000)), 775.0),
    (Parametre(sekil="T", govde=(18000, 8000), kanat=(4000, 3000)), 775.0),
    (Parametre(sekil="L", govde=(18000, 8000), kanat=(6000, 4000)), 500.0),
    (Parametre(sekil="U", govde=(18000, 8000), kanat=(4000, 4000)), 500.0),
])
def test_iki_kanal_yuzey_tepesi_mahya_ile_esit(p, sacak):
    """Yüzey köşelerinden en yüksek nokta (kanal 1) = iskelet mahya kotu (kanal 2); birleşmiş yüzey 0."""
    y, b = cati_yuzeyleri(dis_hat(p), sacak, 33.0, 6600.0)
    assert b.dusen == 0 and b.birlesmis == 0
    assert b.yuzey_azami_z == pytest.approx(b.mahya_kotu, abs=0.1)
