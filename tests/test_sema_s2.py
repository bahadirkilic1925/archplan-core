from bina.sema import Meta, Nokta2, Cokgen, Prizma, Duvar, Bosluk, Merdiven, Kat, Bina, Soru

M = Meta(kaynak="sentetik", guven="DOGRULANDI")


def K(a=1000.0):
    return Cokgen(dis=[Nokta2(x=0, y=0), Nokta2(x=a, y=0), Nokta2(x=a, y=a), Nokta2(x=0, y=a)])


def test_aciklik_turu_ve_kaba_prizma():
    b = Bosluk(id="b", tur="aciklik", duvar_id="d", prizma=Prizma(taban=K(200), z0=0, yukseklik=2100), meta=M)
    d = Duvar(id="d", kalinlik=250, prizma=Prizma(taban=K(250), z0=0, yukseklik=2800),
              kaba_prizma=Prizma(taban=K(200), z0=0, yukseklik=2800), meta=M)
    assert b.tur == "aciklik" and d.kaba_prizma.taban.dis[2].x == 200.0


def test_merdiven_pafta_kutu_sorular():
    m = Merdiven(id="m", prizma=Prizma(taban=K(3000), z0=0, yukseklik=2800), meta=M)
    k = Kat(no=0, ad="Z", kot=0, yukseklik=2800, dis_hat=K(10000), merdivenler=[m], pafta_kutu=K(30000), meta=M)
    b = Bina(ad="x", katlar=[k], meta=M, sorular=[Soru(nerede="K0.BS003", ne="yükseklik", ayrinti="etiket yok")])
    assert b.sorular[0].kaynak == "adaptor" and b.kat(0).pafta_kutu is not None
    assert Bina.model_validate_json(b.model_dump_json()) == b
