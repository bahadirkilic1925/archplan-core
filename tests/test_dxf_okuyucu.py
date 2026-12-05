"""Round trip with known truth: synthetic Bina -> DXF -> geometry-first reader -> adaptor -> Bina, compared at 1 mm.

The reader never sees the synthetic model; truth is only used for comparison.
"""
import ezdxf
import pytest
from shapely.affinity import translate
from shapely.ops import unary_union

from algi.a1.adaptor import cevir
from algi.okuma.dxf_okuyucu import oku
from bina.geometri.cokgen import shapely_e
from dogrula.benchmark import shape_err
from dogrula.sentetik.dxf_yaz import dxf_yaz
from dogrula.sentetik.uretici import Parametre, uret

TOL_MM = 1.0
PROJE = {"kat_yuksekligi": 2.8, "subasman": 0.0}

CASES = [
    Parametre(sekil="dikdortgen", govde=(12000, 9000), kat_sayisi=2, mahal_sayisi=1),
    Parametre(sekil="L", govde=(14000, 8000), kanat=(6000, 5000), kat_sayisi=2, mahal_sayisi=1),
    Parametre(sekil="T", govde=(18000, 8000), kanat=(10000, 4000), kat_sayisi=1, mahal_sayisi=1),
    Parametre(sekil="U", govde=(16000, 10000), kanat=(4000, 5000), kat_sayisi=2, mahal_sayisi=1),
    Parametre(sekil="dikdortgen", govde=(12000, 9000), kat_sayisi=3, kademe=1000.0, mahal_sayisi=1),
]


def _walls(kat):
    return unary_union([shapely_e(d.prizma.taban) for d in kat.duvarlar])


def _read(path, denizlik_m=0.9):
    r = oku(path, denizlik_m=denizlik_m)   # sill height is an architect DECLARATION (generator default 900 mm)
    b, sorular = cevir(r.sozluk, proje=PROJE, ad="test")
    assert b is not None, [s.ayrinti for s in sorular + r.sorular]
    return r, b


def _aligned(truth, got):
    """Translate truth so that floor 0 sits where the reader put it (reader origin = wall-bbox min of floor 0)."""
    x0, y0, _, _ = _walls(truth.kat(0)).bounds
    return lambda g: translate(g, -x0, -y0)


@pytest.mark.parametrize("p", CASES, ids=lambda p: f"{p.sekil}-{p.kat_sayisi}k-kademe{p.kademe:g}")
@pytest.mark.parametrize("birim_metre", [100.0, 1000.0], ids=["cm", "mm"])
def test_round_trip_1mm(tmp_path, p, birim_metre):
    truth = uret(p)
    f = tmp_path / "plan.dxf"
    dxf_yaz(truth, f, birim_metre=birim_metre)
    r, got = _read(f)
    assert r.rapor["mm_birim"] == pytest.approx(1000.0 / birim_metre)
    assert len(got.katlar) == len(truth.katlar)
    T = _aligned(truth, got)
    for kt, kg in zip(truth.katlar, got.katlar):
        assert len(kg.duvarlar) == len(kt.duvarlar)
        assert len(kg.kolonlar) == len(kt.kolonlar)
        assert sorted(b.tur for b in kg.bosluklar) == sorted(b.tur for b in kt.bosluklar)
        # wall footprint union: Hausdorff distance at 1 mm
        assert shape_err(T(_walls(kt)), _walls(kg)) <= TOL_MM
        # columns and openings: every true element has a read element within 1 mm (centre and footprint)
        for kind in ("kolonlar", "bosluklar"):
            for e in getattr(kt, kind):
                gt = T(shapely_e(e.prizma.taban))
                best = min(getattr(kg, kind), key=lambda g: shapely_e(g.prizma.taban).centroid.distance(gt.centroid))
                assert gt.hausdorff_distance(shapely_e(best.prizma.taban)) <= TOL_MM
                assert best.prizma.yukseklik == pytest.approx(e.prizma.yukseklik, abs=TOL_MM)
                assert best.prizma.z0 == pytest.approx(e.prizma.z0, abs=TOL_MM)
        # rooms: one named room = NET inner area of the floor. The generator's room ignores columns; the net room
        # is derived from the generator's own geometry (room minus true columns), never from the reader's output.
        assert [m.ad for m in kg.mahaller] == [m.ad for m in kt.mahaller]
        cols = unary_union([shapely_e(c.prizma.taban) for c in kt.kolonlar])
        for mt, mg in zip(kt.mahaller, kg.mahaller):
            net = T(shapely_e(mt.sinir).difference(cols))
            assert net.symmetric_difference(shapely_e(mg.sinir)).area <= TOL_MM * net.length


def test_layer_names_are_not_used(tmp_path):
    """Same result when every entity is moved to layer '0' (name-independent detection)."""
    truth = uret(CASES[1])
    f, g = tmp_path / "a.dxf", tmp_path / "b.dxf"
    dxf_yaz(truth, f)
    doc = ezdxf.readfile(str(f))
    for e in doc.modelspace():
        e.dxf.layer = "0"
    doc.saveas(str(g))
    ra, rb = oku(f), oku(g)
    assert ra.rapor == rb.rapor
    ba, _ = cevir(ra.sozluk, proje=PROJE, ad="a")
    bb, _ = cevir(rb.sozluk, proje=PROJE, ad="b")
    for ka, kb in zip(ba.katlar, bb.katlar):
        assert _walls(ka).symmetric_difference(_walls(kb)).area == pytest.approx(0.0, abs=1e-6)


def test_unknowns_become_questions_not_values(tmp_path):
    """Window sill is not in the drawing: a question, closed by a declaration. Storeys align on columns (no question)."""
    truth = uret(CASES[0])
    f = tmp_path / "plan.dxf"
    dxf_yaz(truth, f)
    r = oku(f)
    ne = {s.ne for s in r.sorular}
    assert "denizlik" in ne and "kat hizalaması" not in ne
    assert r.sozluk["kat"][1]["oteleme"]["kaynak"].startswith("kolon izi")
    assert "denizlik" not in {s.ne for s in oku(f, denizlik_m=0.9).sorular}   # declared -> no question
    assert "birim" not in ne   # generator writes $INSUNITS; header and geometry agree


def test_without_columns_alignment_is_a_question(tmp_path):
    """No column anchor -> envelope-centre fallback, and it is ASKED, not silently assumed."""
    truth = uret(CASES[0])
    f, g = tmp_path / "plan.dxf", tmp_path / "nocol.dxf"
    dxf_yaz(truth, f)
    doc = ezdxf.readfile(str(f))
    for e in list(doc.modelspace().query("LWPOLYLINE")):
        xs = [q[0] for q in e.get_points("xy")]; ys = [q[1] for q in e.get_points("xy")]
        if abs((max(xs) - min(xs)) - (max(ys) - min(ys))) < 1e-6 and max(xs) - min(xs) <= 50:   # 300 mm squares (cm)
            doc.modelspace().delete_entity(e)
    doc.saveas(str(g))
    r = oku(g, denizlik_m=0.9)
    assert r.rapor["kolon"] == 0 and any(s.ne == "kat hizalaması" for s in r.sorular)


def test_unlabelled_room_split_is_reported(tmp_path):
    """Two room names in one closed region (no partition wall drawn): reported, not silently split."""
    truth = uret(Parametre(sekil="dikdortgen", govde=(12000, 9000), kat_sayisi=1, mahal_sayisi=2))
    f = tmp_path / "plan.dxf"
    dxf_yaz(truth, f)
    r = oku(f)
    assert any(s.ne == "mahal sınırı" for s in r.sorular)
    b, _ = cevir(r.sozluk, proje=PROJE, ad="t")
    assert len(b.kat(0).mahaller) == 1 and b.kat(0).mahaller[0].meta.guven == "TAHMIN"


def test_regression_rotated_drawing_opening_as_deep_as_wall(tmp_path):
    """Benchmark rot_30 case 213: wall 300 mm = window depth, drawing rotated 30 deg. GEOS returned a zero
    intersection for the near-coincident rectangles and a window was read as a wall."""
    import random

    from dogrula.benchmark import _perturb
    p = Parametre(sekil="T", govde=(12000.0, 7200.0), kanat=(6800.0, 3900.0), kat_sayisi=1, kat_yukseklik=3200.0,
                  duvar_kalinlik=300.0, kolon=300.0, mahal_sayisi=1)
    raw, f = tmp_path / "raw.dxf", tmp_path / "rot.dxf"
    dxf_yaz(uret(p), raw)
    _perturb(raw, f, "rot_30", random.Random(0))
    r = oku(f, denizlik_m=0.9)
    assert r.rapor["duvar"] == 8 and r.rapor["bosluk"] == 7


def test_ablation_name_based_baseline_breaks_when_names_change(tmp_path):
    """Why geometry first: the name-based baseline is perfect while names match its dictionary and loses the
    model as soon as they do not. The geometry-first reader gives the same model either way."""
    truth = uret(CASES[0])
    f, g = tmp_path / "a.dxf", tmp_path / "b.dxf"
    dxf_yaz(truth, f)
    doc = ezdxf.readfile(str(f))
    for e in doc.modelspace():
        e.dxf.layer = "0"
    doc.saveas(str(g))
    base_ok, _ = cevir(oku(f, denizlik_m=0.9, siniflama="katman").sozluk, proje=PROJE, ad="x")
    base_bad, _ = cevir(oku(g, denizlik_m=0.9, siniflama="katman").sozluk, proje=PROJE, ad="x")
    geo, _ = cevir(oku(g, denizlik_m=0.9).sozluk, proje=PROJE, ad="x")
    assert base_ok is not None and len(base_ok.katlar) == len(truth.katlar)
    assert base_bad is None
    assert geo is not None and len(geo.katlar) == len(truth.katlar)


# R1d / R1e, dev seed 11 of the benchmark (`line_pairs` cases 102 and 224):
# - narrow T stem: the two end lines of the walls either side of the junction are 4.2 m apart and paired into a
#   25 x 420 cm wall closing the junction (the thickness filter looked at the short side, not the separation);
# - U on 4 sheets: the inner faces of the side walls, one per sheet, are equal parallel lines at equal spacing and
#   were taken as an 8-riser stair; the walls survived only because their end lines rebuilt them, which the fix above
#   stopped, and 2 windows per storey lost their host wall.
LINE_CASES = CASES[:4] + [
    Parametre(sekil="T", govde=(20500.0, 7400.0), kanat=(4700.0, 4200.0), kat_sayisi=2, kat_yukseklik=3000.0, duvar_kalinlik=250.0,
              kolon=500.0, pencere=(1200.0, 1400.0, 900.0), mahal_sayisi=1),
    Parametre(sekil="U", govde=(11200.0, 13600.0), kanat=(3500.0, 5900.0), kat_sayisi=4, kat_yukseklik=3000.0, duvar_kalinlik=250.0,
              kolon=500.0, pencere=(1200.0, 1400.0, 900.0), mahal_sayisi=1),
]


@pytest.mark.parametrize("p", LINE_CASES, ids=lambda p: f"{p.sekil}-{p.govde[0]:g}")
def test_walls_drawn_as_loose_lines(tmp_path, p):
    """Issue R1: walls drawn as LINEs up to the column faces. The load-bearing body (walls + columns) and every
    opening must still be read at 1 mm."""
    import random

    from dogrula.benchmark import _body, _perturb
    truth = uret(p)
    raw, f = tmp_path / "raw.dxf", tmp_path / "lines.dxf"
    dxf_yaz(truth, raw)
    _perturb(raw, f, "line_pairs", random.Random(0))
    assert not any(e.dxftype() == "LWPOLYLINE" and e.dxf.layer == "DUVAR" for e in ezdxf.readfile(str(f)).modelspace())
    r, got = _read(f)
    T = _aligned(truth, got)
    for kt, kg in zip(truth.katlar, got.katlar):
        assert shape_err(T(_body(kt)), _body(kg)) <= TOL_MM
        assert len(kg.kolonlar) == len(kt.kolonlar) and len(kg.bosluklar) == len(kt.bosluklar)


@pytest.mark.parametrize("p", CASES[:4], ids=lambda p: p.sekil)
def test_walls_broken_at_openings(tmp_path, p):
    """Issue R2: walls cut at every opening (glazing rectangle in a window gap; empty door gap with leaf + swing).
    Chains are merged only where geometry and the written tag width agree."""
    import random

    from dogrula.benchmark import _perturb
    truth = uret(p)
    raw, f = tmp_path / "raw.dxf", tmp_path / "broken.dxf"
    dxf_yaz(truth, raw)
    _perturb(raw, f, "broken_walls", random.Random(0))
    r, got = _read(f)
    T = _aligned(truth, got)
    for kt, kg in zip(truth.katlar, got.katlar):
        assert len(kg.duvarlar) == len(kt.duvarlar)
        assert shape_err(T(_walls(kt)), _walls(kg)) <= TOL_MM
        assert sorted(b.tur for b in kg.bosluklar) == sorted(b.tur for b in kt.bosluklar)


def test_untagged_gap_is_not_bridged(tmp_path):
    """Without a tag whose written width matches the gap, a gap between two collinear wall pieces stays a gap:
    one channel alone never merges."""
    import random

    from dogrula.benchmark import _perturb
    truth = uret(CASES[0])
    raw, f, g = tmp_path / "raw.dxf", tmp_path / "broken.dxf", tmp_path / "notag.dxf"
    dxf_yaz(truth, raw)
    _perturb(raw, f, "broken_walls", random.Random(0))
    doc = ezdxf.readfile(str(f))
    for e in list(doc.modelspace().query("TEXT")):
        if e.dxf.text.startswith("K"):
            doc.modelspace().delete_entity(e)
    doc.saveas(str(g))
    r = oku(g, denizlik_m=0.9)
    k0 = r.sozluk["kat"][0]
    assert not any(b["dograma_cinsi"]["deger"] == "kapi" for b in k0["bosluk"])
    assert len(k0["duvar_govde"]) > len(uret(CASES[0]).kat(0).duvarlar)   # the door wall stays in two pieces


def test_square_column_as_thick_as_the_wall_stays_a_column(tmp_path):
    """Benchmark seed 7, `none` cases 210/220: with 300 mm walls and 300x300 columns, a column on the wall's face
    lines was chained into a wall cut at an opening and lost. Squares are never wall pieces."""
    p = Parametre(sekil="U", govde=(10900.0, 7300.0), kanat=(3500.0, 4200.0), kat_sayisi=1, kat_yukseklik=2800.0,
                  duvar_kalinlik=300.0, kolon=300.0, kapi=(900.0, 2100.0), pencere=(1200.0, 1400.0, 900.0),
                  mahal_sayisi=1)
    truth = uret(p)
    f = tmp_path / "u.dxf"
    dxf_yaz(truth, f)
    r = oku(f, denizlik_m=0.9)
    k = r.sozluk["kat"][0]
    assert len(k["kolon"]) == len(truth.kat(0).kolonlar)
    assert len(k["duvar_govde"]) == len(truth.kat(0).duvarlar)


def test_untagged_gap_ends_a_chain_without_rejecting_it(tmp_path):
    """Benchmark seed 7, `broken_walls` case 265: in a U plan whose courtyard is exactly 3000 mm wide, the two back
    walls lie on the same face lines. The courtyard gap has no tag, so it must END the chain, not reject the
    tag-confirmed window before it (the wall was left in three pieces)."""
    import random

    from dogrula.benchmark import _perturb
    p = Parametre(sekil="U", govde=(9000.0, 7900.0), kanat=(3000.0, 5500.0), kat_sayisi=1, kat_yukseklik=3200.0,
                  duvar_kalinlik=300.0, kolon=500.0, kapi=(900.0, 2100.0), pencere=(1200.0, 1400.0, 900.0),
                  mahal_sayisi=1)
    truth = uret(p)
    raw, f = tmp_path / "raw.dxf", tmp_path / "broken.dxf"
    dxf_yaz(truth, raw)
    _perturb(raw, f, "broken_walls", random.Random(0))
    r, got = _read(f)
    T = _aligned(truth, got)
    kt, kg = truth.kat(0), got.katlar[0]
    assert len(kg.duvarlar) == len(kt.duvarlar)
    assert shape_err(T(_walls(kt)), _walls(kg)) <= TOL_MM
