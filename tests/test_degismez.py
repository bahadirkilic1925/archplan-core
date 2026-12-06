from bina.degismez import kabul, kontrol
from bina.sema import Bina, Bosluk, Cokgen, Kolon, Meta, Nokta2, Prizma
from dogrula.sentetik.uretici import Parametre, uret

M = Meta(kaynak="sentetik", guven="DOGRULANDI")


def P(*xy):
    return Cokgen(dis=[Nokta2(x=x, y=y) for x, y in xy])


def test_sentetik_bina_temiz():
    b = uret(Parametre(sekil="T", govde=(18000, 8000), kanat=(10000, 4000), kat_sayisi=3))
    assert kontrol(b) == [] and kabul(b)


def test_kat_yuksekligi_kotla_uyumsuz_D1():
    b = uret(Parametre(sekil="dikdortgen", govde=(10000, 10000), kat_sayisi=2))
    d = b.model_dump(); d["katlar"][0]["yukseklik"] = 3000.0
    ihl = kontrol(Bina.model_validate(d))
    assert any(i.kod == "D1_KAT_KOT" for i in ihl)


def test_ust_kat_kolonu_bostaysa_D2():
    b = uret(Parametre(sekil="dikdortgen", govde=(10000, 10000), kat_sayisi=2))
    d = b.model_dump()
    d["katlar"][1]["kolonlar"].append(Kolon(id="kat1-kolon-x", meta=M,
        prizma=Prizma(taban=P((5000, 5000), (5300, 5000), (5300, 5300), (5000, 5300)), z0=2800.0, yukseklik=2800.0)).model_dump())
    ihl = kontrol(Bina.model_validate(d))
    assert [i.eleman_id for i in ihl if i.kod == "D2_KOLON_SUREKLI"] == ["kat1-kolon-x"]


def test_bosluk_duvar_disinda_D3():
    b = uret(Parametre(sekil="dikdortgen", govde=(10000, 10000), kat_sayisi=1))
    d = b.model_dump()
    d["katlar"][0]["bosluklar"].append(Bosluk(id="kat0-pencere-x", tur="pencere", duvar_id="kat0-duvar-0", meta=M,
        prizma=Prizma(taban=P((4000, 3000), (5200, 3000), (5200, 3200), (4000, 3200)), z0=900.0, yukseklik=1400.0)).model_dump())
    ihl = kontrol(Bina.model_validate(d))
    assert any(i.kod == "D3_BOSLUK_DUVARDA" and i.eleman_id == "kat0-pencere-x" for i in ihl)


def test_bosluk_kirise_giriyorsa_D3():
    b = uret(Parametre(sekil="dikdortgen", govde=(10000, 10000), kat_sayisi=1))
    d = b.model_dump()
    d["katlar"][0]["bosluklar"][0]["prizma"]["yukseklik"] = 2900.0
    ihl = kontrol(Bina.model_validate(d))
    assert any(i.kod == "D3_BOSLUK_DUVARDA" for i in ihl)


def test_duvar_dis_hat_disinda_D4():
    b = uret(Parametre(sekil="dikdortgen", govde=(10000, 10000), kat_sayisi=1))
    d = b.model_dump()
    d["katlar"][0]["duvarlar"][0]["prizma"]["taban"]["dis"][0]["x"] = -500.0
    ihl = kontrol(Bina.model_validate(d))
    assert any(i.kod == "D4_DUVAR_DISHATTA" for i in ihl)


def test_alt_kat_kolonu_ustte_devam_etmiyorsa_D2_YUKARI_kademe_beyani_susturur():
    """Kural: kolonlar devam etmeli; kademe yalnız beyanla."""
    b = uret(Parametre(sekil="dikdortgen", govde=(18000, 8000), kat_sayisi=2))
    d = b.model_dump()
    d["katlar"][1]["kolonlar"] = d["katlar"][1]["kolonlar"][1:]          # üst katta bir kolon eksik (okuma kaybı)
    eksik = d["katlar"][0]["kolonlar"][0]["id"]
    ihl = kontrol(Bina.model_validate(d))
    assert [i.eleman_id for i in ihl if i.kod == "D2_KOLON_SUREKLI_YUKARI"] == [eksik]
    d["kademe"] = True
    assert not [i for i in kontrol(Bina.model_validate(d)) if i.kod == "D2_KOLON_SUREKLI_YUKARI"]


def test_gecersiz_taban_D8():
    """G4: a bowtie base (zero area, self-intersecting) breaks the cuts of generation."""
    b = uret(Parametre(sekil="dikdortgen", govde=(10000, 10000), kat_sayisi=2))
    d = b.model_dump()
    d["katlar"][0]["kolonlar"].append(Kolon(id="kat0-kolon-x", meta=M,
        prizma=Prizma(taban=P((5000, 5000), (5300, 5300), (5300, 5000), (5000, 5300)), z0=0.0, yukseklik=2800.0)).model_dump())
    ihl = kontrol(Bina.model_validate(d))
    assert [i.eleman_id for i in ihl if i.kod == "D8_TABAN_GECERLI"] == ["kat0-kolon-x"]
