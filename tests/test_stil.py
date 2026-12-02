from turet.stil import katman, yukle


def test_katalog_okunur():
    s = yukle()
    assert s["birim"] == "cm"
    assert katman(s, "kesit", "kesilen_duvar") == ("A-SECT-WALL", 50, 7)
    assert katman(s, "gorunus", "kutle") == ("A-ELEV-OUTL", 50, 7)
    assert s["gorunus"]["derinlik_ince_mm"] == 500 and s["kesit"]["pencere_kasa_mm"] == 40
