"""The fictional house end to end: the draft is drafted 'like an office' (0.4 deg rotation, mm, office layer names,
sigma 0.1 mm vertex noise). Everything is checked against the DESIGN, which the pipeline never sees."""
import pytest
from shapely.affinity import rotate, translate
from shapely.geometry import box
from shapely.ops import unary_union

from algi.a1.adaptor import cevir
from algi.okuma.dxf_okuyucu import oku
from bina.geometri.cokgen import shapely_e
from examples.kurgu_ev.tasarim import COLUMN, DECLARATION, DESIGN, SILL_M, yaz
from pipeline import run


@pytest.fixture(scope="module")
def draft(tmp_path_factory):
    return yaz(tmp_path_factory.mktemp("ev") / "taslak.dxf")


def test_reader_matches_design(draft):
    r = oku(draft, denizlik_m=SILL_M)
    assert r.sorular == []                                    # nothing had to be guessed
    for k, (title, st) in zip(r.sozluk["kat"], DESIGN.items()):
        assert k["pafta_adi"] == title
        assert len(k["duvar_govde"]) == len(st["outer_walls"]) + len(st["inner_walls"])
        assert len(k["kolon"]) == len(st["columns"]) and len(k["bosluk"]) == len(st["openings"])
        assert sorted(b["ad"]["deger"] for b in k["bolge"]) == sorted(n for n, _ in st["rooms"])
    assert r.sozluk["kat"][1]["oteleme"]["kaynak"] == "kolon izi (6 kolon)"


def _within(a, b, tol_mm=1.0) -> bool:
    """No region where a and b disagree is wider than tol_mm.
    Vertex-based Hausdorff is the wrong instrument here: at T-junctions the model can keep zero-width slits
    (~1e-9 mm, floating point) that carry no area but change the union's topology, and their vertices sit half a
    wall away from the truth boundary (measured: 115 mm 'error' with every disagreement thinner than 0.1 mm)."""
    return a.symmetric_difference(b).buffer(-tol_mm / 2).is_empty


def test_model_geometry_at_1mm(draft):
    r = oku(draft, denizlik_m=SILL_M)
    b, _ = cevir(r.sozluk, proje=DECLARATION, ad="ev")
    def design_walls(st):
        return rotate(unary_union([box(*w) for w in st["outer_walls"] + st["inner_walls"]]), 0.4, origin=(0, 0))
    x0, y0, _, _ = design_walls(DESIGN["ZEMİN KAT PLANI"]).bounds
    for kat, st in zip(b.katlar, DESIGN.values()):
        got = unary_union([shapely_e(d.prizma.taban) for d in kat.duvarlar])
        assert _within(translate(design_walls(st), -x0, -y0), got)
        cols = [translate(rotate(box(cx, cy, cx + COLUMN, cy + COLUMN), 0.4, origin=(0, 0)), -x0, -y0) for cx, cy in st["columns"]]
        for c in kat.kolonlar:
            g = shapely_e(c.prizma.taban)
            assert any(_within(t, g) for t in cols)
    assert b.katlar[0].kot == 450.0 and b.katlar[1].kot == 3450.0
    assert any(y.id.startswith("teras") for y in b.cati.yuzeyler)     # the one-storey entrance gets a flat roof


def test_pipeline_and_independent_audit(draft, tmp_path):
    s = run(draft, tmp_path / "out", proje=DECLARATION, denizlik_m=SILL_M)
    assert s["model"] and s["ifc_errors"] == 0
    assert all(v.startswith("PASS") for v in s["independent_audit"].values()), s["independent_audit"]


def test_stair_read_from_risers_and_cut_along_its_flight(draft, tmp_path):
    """G1 on a drafted house: 16 riser lines at 1 mm from the design, step 1 at the north end, the upper slab open over
    the flight, and section C-C along it audited against the raw draft (risers 16 / 16)."""
    import json
    r = oku(draft, denizlik_m=SILL_M)
    b, _ = cevir(r.sozluk, proje=DECLARATION, ad="ev")
    design = DESIGN["ZEMİN KAT PLANI"]["stair"]
    x0, y0, _, _ = rotate(unary_union([box(*w) for w in DESIGN["ZEMİN KAT PLANI"]["outer_walls"] +
                                       DESIGN["ZEMİN KAT PLANI"]["inner_walls"]]), 0.4, origin=(0, 0)).bounds
    md = b.katlar[0].merdivenler[0]
    assert len(md.rihtlar) == len(design) and md.riht_yukseklik == 3000.0 / len(design)
    for rt, (a, c, y) in zip(md.rihtlar, design):
        ends = [translate(rotate(box(x, y, x, y), 0.4, origin=(0, 0)), -x0, -y0).centroid for x in (a, c)]
        assert max(abs(p.x - q.x) + abs(p.y - q.y) for p, q in zip(ends, (rt.a, rt.b))) <= 1.0
    slab = next(d for d in b.katlar[1].dosemeler if d.id.endswith("-doseme"))
    assert len(slab.prizma.taban.delikler) == 1                       # open over the flight
    s = run(draft, tmp_path / "out", proje=DECLARATION, denizlik_m=SILL_M)
    assert s["independent_audit"]["section_C"].startswith("PASS")
    c = json.loads((tmp_path / "out" / "AUDIT.json").read_text(encoding="utf-8"))["section_C"]
    assert [(x["risers_plan"], x["risers_section"]) for x in c["bands"]] == [(16, 16), (0, 0)]
