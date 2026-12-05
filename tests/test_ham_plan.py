"""V7: the audits read drafts whose walls are loose LINE pairs or cut at every opening (dogrula/ham_plan.py).

The strongest check is an instrument check: one building drawn in three drafting styles must give the audit the SAME
raw reading at 1 mm (cut intervals, visible facade openings). Then the full chain must pass on each style, and the
audits must still fail on corrupted output (a channel that never fails is dead). Unit tests pin the rules that keep
clutter, door leaves, stairs and wall pieces out."""
import json
import random
import shutil

import ezdxf
import pytest
from shapely.geometry import LineString, Polygon

from dogrula import denetim
from dogrula.benchmark import _perturb
from dogrula.ham_plan import _attached, _flights, read_storeys
from dogrula.sentetik.dxf_yaz import dxf_yaz
from dogrula.sentetik.uretici import uret
from pipeline import run
from tests.test_dxf_okuyucu import CASES
from turet.stil import katman, yukle

STIL = yukle()
STYLES = ["line_pairs", "broken_walls"]


def _plans(tmp, p):
    clean = tmp / "clean.dxf"
    dxf_yaz(uret(p), clean)
    out = {"clean": clean}
    for k in STYLES:
        out[k] = tmp / f"{k}.dxf"
        _perturb(clean, out[k], k, random.Random(0))
    return out


@pytest.fixture(scope="module", params=range(len(CASES)), ids=lambda i: f"{CASES[i].sekil}-{i}")
def plans(request, tmp_path_factory):
    p = CASES[request.param]
    return p, _plans(tmp_path_factory.mktemp("v7"), p)


def _same(a, b, tol=1.0):
    assert len(a) == len(b), (a, b)
    for x, y in zip(a, b):
        assert len(x) == len(y), (x, y)
        for (p, q), (r, s) in zip(sorted(x), sorted(y)):
            assert abs(p - r) <= tol and abs(q - s) <= tol, ((p, q), (r, s))


def test_three_drafting_styles_give_the_same_cut_intervals(plans):
    p, f = plans
    a, b = p.govde
    for hat in (((a / 2 + 350, -2000.0), (a / 2 + 350, b + 2000.0)), ((-2000.0, b / 2 + 350), (a + 2000.0, b / 2 + 350))):
        ref = denetim.plan_intervals(f["clean"], hat)
        assert any(ref), "the cut line must cross the building"
        for k in STYLES:
            _same(denetim.plan_intervals(f[k], hat), ref)


def test_three_drafting_styles_give_the_same_facade_openings(plans):
    p, f = plans
    a, b = p.govde
    for hat in (((-1000.0, -5000.0), (a + 1000.0, -5000.0)), ((-5000.0, b + 1000.0), (-5000.0, -1000.0))):
        ref, rmin = denetim.plan_facade_openings(f["clean"], hat, STIL)
        assert any(ref), "the facade must show openings"
        for k in STYLES:
            got, gmin = denetim.plan_facade_openings(f[k], hat, STIL)
            assert abs(gmin - rmin) <= 1.0
            _same(got, ref)


@pytest.mark.parametrize("style", STYLES)
def test_every_audit_passes_on_line_and_cut_walls(plans, style, tmp_path):
    p, f = plans
    run(f[style], tmp_path / "out", proje={"kat_yuksekligi": p.kat_yukseklik / 1000, "subasman": 0.0, "kademe": p.kademe > 0},
        denizlik_m=p.pencere[2] / 1000)
    a = json.loads((tmp_path / "out" / "AUDIT.json").read_text(encoding="utf-8"))
    bad = {k: v.get("problems") for k, v in a.items() if k != "dimensions" and not v.get("ok")}
    assert not bad, bad
    assert all(v["ok"] for v in a["dimensions"].values())


# --- the audits still fail on corrupted output, on a line-drawn plan -------------------------------------------------
@pytest.fixture(scope="module")
def line_run(tmp_path_factory):
    p = CASES[1]   # L shape, 2 storeys
    d = tmp_path_factory.mktemp("v7m")
    f = _plans(d, p)["line_pairs"]
    proje = {"kat_yuksekligi": p.kat_yukseklik / 1000, "subasman": 0.0, "kademe": False}
    run(f, d / "out", proje=proje, denizlik_m=p.pencere[2] / 1000)
    return f, d / "out", proje


def _rerun_audit(out):
    return json.loads((out / "AUDIT.json").read_text(encoding="utf-8"))


def test_a_cut_wall_moved_5_mm_fails_on_a_line_drawn_plan(line_run, tmp_path):
    from bina.sema import Bina
    plan, out, _ = line_run
    b = Bina.model_validate(json.loads((out / "model.json").read_text(encoding="utf-8")))
    from pipeline import _section_lines
    hat = _section_lines(b)["A"]
    m = tmp_path / "m.dxf"
    shutil.copy(out / "10_section_A-A.dxf", m)
    doc = ezdxf.readfile(str(m))
    lay = katman(STIL, "kesit", "kesilen_duvar")[0]
    walls = [e for e in doc.modelspace().query("LWPOLYLINE") if e.dxf.layer == lay and e.closed]
    w = min(walls, key=lambda e: max(x for x, _ in e.get_points("xy")) - min(x for x, _ in e.get_points("xy")))
    w.set_points([(x + 0.5, y) for x, y in w.get_points("xy")], format="xy")      # cm file: 5 mm
    doc.saveas(str(m))
    bands = [(k.kot, k.kot + k.yukseklik) for k in b.katlar]
    assert denetim.kesit_denetle(plan, out / "10_section_A-A.dxf", ((hat.a.x, hat.a.y), (hat.b.x, hat.b.y)), bands, STIL).ok
    assert not denetim.kesit_denetle(plan, m, ((hat.a.x, hat.a.y), (hat.b.x, hat.b.y)), bands, STIL).ok


def test_a_deleted_window_fails_on_a_line_drawn_plan(line_run, tmp_path):
    from bina.sema import Bina
    from turet.gorunus import gorunus_hat
    plan, out, _ = line_run
    b = Bina.model_validate(json.loads((out / "model.json").read_text(encoding="utf-8")))
    glaz = katman(STIL, "gorunus", "dograma")[0]
    bands = [(k.kot, k.kot + k.yukseklik) for k in b.katlar]
    for yon in ("on", "arka", "sag", "sol"):
        src = out / f"20_elevation_{yon}.dxf"
        doc = ezdxf.readfile(str(src))
        ws = [e for e in doc.modelspace().query("LWPOLYLINE") if e.dxf.layer == glaz]
        if not ws:
            continue
        doc.modelspace().delete_entity(ws[0])
        m = tmp_path / f"m_{yon}.dxf"
        doc.saveas(str(m))
        h = gorunus_hat(b, yon)
        assert not denetim.gorunus_denetle(plan, m, ((h.a.x, h.a.y), (h.b.x, h.b.y)), bands, STIL).ok
        return
    pytest.fail("no facade with a window")


def test_eaves_5_mm_off_fails_on_a_line_drawn_plan(line_run, tmp_path):
    plan, out, proje = line_run
    lay = katman(STIL, "cati_plani", "oluk")[0]
    m = tmp_path / "roof.dxf"
    doc = ezdxf.readfile(str(out / "30_roof_plan.dxf"))
    for e in doc.modelspace().query("LWPOLYLINE"):
        if e.dxf.layer == lay:
            e.set_points([(x + 0.5, y) for x, y in e.get_points("xy")], format="xy")
    doc.saveas(str(m))
    sacak = float(proje.get("sacak_genisligi", 0.6)) * 1000.0
    assert denetim.cati_denetle(plan, out / "30_roof_plan.dxf", sacak, STIL).ok
    assert not denetim.cati_denetle(plan, m, sacak, STIL).ok


# --- rules ------------------------------------------------------------------------------------------------------------
def test_a_line_with_a_free_end_is_not_a_wall():
    box = [LineString([(0, 0), (100, 0)]), LineString([(100, 0), (100, 20)]), LineString([(100, 20), (0, 20)]),
           LineString([(0, 20), (0, 0)])]
    grid = LineString([(50, -150), (50, 170)])          # crosses the wall, ends in empty space at both ends
    leaf = LineString([(100, 20), (100, 110)])          # door leaf: hinged on a wall corner, ends in the room
    kept = _attached(box + [grid, leaf], [], tol=0.1)
    assert grid not in kept and leaf not in kept and all(s in kept for s in box)


def test_a_flight_of_equal_lines_is_set_aside_but_a_wall_pair_is_not():
    stair = [((0.0, 28.0 * i), (100.0, 28.0 * i)) for i in range(5)]      # cm drawing: 280 mm going
    wall = [((0.0, 500.0), (300.0, 500.0)), ((0.0, 520.0), (300.0, 520.0))]
    out = _flights(stair + wall, unit=10.0)
    assert out == set(range(5))


def _doc_with(polys, texts, arcs=()):
    doc = ezdxf.new()
    doc.header["$INSUNITS"] = 5
    msp = doc.modelspace()
    for pts in polys:
        msp.add_lwpolyline(pts, close=True)
    for t, (x, y) in texts:
        msp.add_text(t).set_placement((x, y))
    for c, r, a0, a1 in arcs:
        msp.add_arc(c, r, a0, a1)
    return doc


def _rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def test_one_tag_one_opening_in_a_cut_wall():
    """A wall piece as long as the window next to it has its short ends on solids and free long sides too;
    the tag goes to the nearest rectangle only."""
    frame = _rect(-1000, -1000, 2000, 1000)
    pieces = [_rect(0, 0, 100, 20), _rect(220, 0, 340, 20), _rect(460, 0, 600, 20)]
    window = _rect(100, 0, 220, 20)      # 120 cm in a 20 cm wall
    piece_120 = _rect(340, 0, 460, 20)   # a 120 cm wall piece next to it
    doc = _doc_with([frame] + pieces + [window, piece_120], [("P1 120/150", (160, 60))])
    polys = [Polygon(p) for p in pieces + [window, piece_120]]
    st = read_storeys(doc, 10.0, [Polygon(frame)], [polys])[0]
    assert [o.rule for o in st.openings] == ["c"]
    assert st.openings[0].poly.equals(Polygon(window))


def test_a_column_between_two_walls_is_not_a_window():
    """30x60 column in a 30 cm wall, a window tag 60 cm wide nearby but stating a different width."""
    frame = _rect(-1000, -1000, 2000, 1000)
    pieces = [_rect(0, 0, 200, 30), _rect(260, 0, 500, 30)]
    column = _rect(200, 0, 260, 30)
    doc = _doc_with([frame] + pieces + [column], [("P1 90/150", (230, 80))])
    st = read_storeys(doc, 10.0, [Polygon(frame)], [[Polygon(p) for p in pieces + [column]]])[0]
    assert st.openings == []


def test_a_door_gap_is_read_from_its_swing_arc():
    frame = _rect(-1000, -1000, 2000, 1000)
    pieces = [_rect(0, 0, 200, 20), _rect(290, 0, 500, 20)]          # 90 cm gap in a 20 cm wall
    doc = _doc_with([frame] + pieces, [("K1 90/210", (245, 80))], arcs=[((200, 0), 90, 0, 90)])
    st = read_storeys(doc, 10.0, [Polygon(frame)], [[Polygon(p) for p in pieces]])[0]
    assert [o.rule + o.kind for o in st.openings] == ["dK"]
    assert st.openings[0].poly.symmetric_difference(Polygon(_rect(200, 0, 290, 20))).area < 1e-6


def test_one_wrong_tag_width_is_caught_on_a_line_drawn_plan(line_run, tmp_path):
    """The audit and the reader share the tag convention (README, known limitations). One tag stating a width 10 cm
    off the drawing must not pass silently: the reader asks a CONFLICT question, and the audit fails a facade."""
    plan, _, proje = line_run
    doc = ezdxf.readfile(str(plan))
    tag = next(e for e in doc.modelspace().query("TEXT") if e.dxf.text.startswith("P"))
    kind, rest = tag.dxf.text.split(" ")
    w, h = rest.split("/")
    tag.dxf.text = f"{kind} {int(w) + 10}/{h}"
    bad = tmp_path / "plan.dxf"
    doc.saveas(str(bad))
    p = CASES[1]
    run(bad, tmp_path / "out", proje=proje, denizlik_m=p.pencere[2] / 1000)
    assert "ÇELİŞKİ" in (tmp_path / "out" / "QUESTIONS.md").read_text(encoding="utf-8")
    a = json.loads((tmp_path / "out" / "AUDIT.json").read_text(encoding="utf-8"))
    assert any(not v.get("ok") for k, v in a.items() if k.startswith("elevation")), a.keys()
