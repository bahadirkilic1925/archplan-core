from algi.a1.pafta_onarim import onar


def _kat(no, ot, kolonlar, govdeler=(), bolgeler=()):
    return {"kat_no": no, "oteleme": {"deger": list(ot)},
            "kolon": [{"kimlik": f"K{no}.KL{i}", "merkez": list(m), "kisa_cm": 30, "uzun_cm": 60, "aci": 0, "kanit": []} for i, m in enumerate(kolonlar)],
            "duvar_govde": [{"kimlik": f"K{no}.G{i}", "cizgiler": [list(l)], "kalinlik_cm": 20} for i, l in enumerate(govdeler)],
            "bolge": [{"kimlik": f"K{no}.B{i}", "sinir": s} for i, s in enumerate(bolgeler)]}


def test_komsu_paftanin_bati_kolonlari_geri_verilir():
    """Zemin (ot 0) ve 1. kat (ot −1200 cm) yan yana; 1. katın batı kolonu x=1200 zemine yazılmış."""
    zemin = _kat(0, (0, 0), [(0, 0), (500, 0), (1000, 0), (1200, 0)], govdeler=[(0, 0, 1000, 0), (1200, 0, 1200, 800)],
                 bolgeler=[[[1210, 10], [1400, 10], [1400, 300]]])
    kat1 = _kat(1, (-1200, 0), [(1700, 0), (2200, 0)])
    eski = {"kat": [zemin, kat1]}
    sorular, devirler = onar(eski, 15.0)
    assert len(devirler) == 1 and devirler[0]["kaynak"] == 0 and devirler[0]["hedef"] == 1 and devirler[0]["kolon"] == 1
    assert [c["merkez"] for c in zemin["kolon"]] == [[0, 0], [500, 0], [1000, 0]]
    assert len(kat1["kolon"]) == 3 and len(kat1["duvar_govde"]) == 1 and len(kat1["bolge"]) == 1 and len(zemin["duvar_govde"]) == 1
    assert any(s.ne == "pafta sızıntısı" for s in sorular)
    assert "pafta sızıntısı" in kat1["kolon"][-1]["kanit"][0]


def test_sizinti_yoksa_dokunmaz():
    zemin = _kat(0, (0, 0), [(0, 0), (500, 0), (1000, 0)])
    kat1 = _kat(1, (-1200, 0), [(1200, 0), (1700, 0), (2200, 0)])
    sorular, devirler = onar({"kat": [zemin, kat1]}, 15.0)
    assert devirler == [] and sorular == [] and len(zemin["kolon"]) == 3 and len(kat1["kolon"]) == 3
