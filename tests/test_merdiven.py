"""G1: stairs from plan projection. The plan's riser lines are read by geometry, their order by the drafter's step
numbers; the section draws each riser where the cut line crosses that riser line in the plan; the independent audit
re-reads both FILES and must fail when a riser is off, missing, too high, or the flight rises the wrong way."""
import json
import math
import random

import ezdxf
import pytest
from shapely.affinity import rotate
from shapely.geometry import Point
from shapely.ops import unary_union

import pipeline
from algi.a1.adaptor import cevir
from algi.okuma.dxf_okuyucu import oku
from bina.geometri.cokgen import shapely_e
from bina.geometri.prizma import Hat
from bina.sema import Nokta2
from dogrula.benchmark import _perturb
from dogrula.denetim import kesit_denetle
from dogrula.metamorfik import dondur
from dogrula.sentetik.dxf_yaz import dxf_yaz
from dogrula.sentetik.uretici import Parametre, uret
from turet.kesit import kesit_dxf, kesit_ogeleri
from turet.stil import katman, yukle

S = yukle()
SHAPES = [Parametre(sekil="dikdortgen", govde=(12000, 9000), kat_sayisi=3, merdiven=(16, 280.0, 1000.0)),
          Parametre(sekil="L", govde=(14000, 9000), kanat=(5000, 4000), kat_sayisi=2, kat_yukseklik=3000,
                    duvar_kalinlik=250, merdiven=(17, 270.0, 1100.0)),
          Parametre(sekil="U", govde=(18000, 10000), kanat=(5000, 4000), kat_sayisi=2, kat_yukseklik=3200,
                    merdiven=(18, 290.0, 1200.0)),
          Parametre(sekil="T", govde=(16000, 9000), kanat=(6000, 4000), kat_sayisi=4, merdiven=(16, 280.0, 1000.0))]
REC = SHAPES[0]


def _proje(p):
    return {**pipeline.DEFAULT_DECLARATION, "kat_yuksekligi": p.kat_yukseklik / 1000.0}


def _read(path, p):
    r = oku(path, denizlik_m=0.9)
    b, q = cevir(r.sozluk, proje=_proje(p), ad="t")
    return b, r.sorular + q


def _riser_error(truth, got, deg):
    """Max distance between true and read riser end points, truth rotated like the drawing and moved by the
    floor-0 body bbox offset (the model's origin convention); None if counts or order differ."""
    rot = (lambda g: rotate(g, deg, origin=(0, 0))) if deg else (lambda g: g)

    def body(k):
        return unary_union([shapely_e(e.prizma.taban) for e in k.duvarlar + k.kolonlar])
    tb, gb = rot(body(truth.katlar[0])), body(got.katlar[0])
    ox, oy = gb.bounds[0] - tb.bounds[0], gb.bounds[1] - tb.bounds[1]
    err = 0.0
    for kt, kg in zip(truth.katlar, got.katlar):
        if len(kt.merdivenler) != len(kg.merdivenler):
            return None
        for a, b in zip(kt.merdivenler, kg.merdivenler):
            if not b.rihtlar or len(a.rihtlar) != len(b.rihtlar) or abs(a.riht_yukseklik - b.riht_yukseklik) > 1e-6:
                return None
            for x, y in zip(a.rihtlar, b.rihtlar):
                for pa, pb in ((x.a, y.a), (x.b, y.b)):
                    q = rot(Point(pa.x, pa.y))
                    err = max(err, math.hypot(q.x + ox - pb.x, q.y + oy - pb.y))
    return err


@pytest.mark.parametrize("kind", ["none", "units_mm", "no_layers", "rot_30", "jitter_0.5", "line_pairs",
                                  "broken_walls", "clutter", "messy"])
@pytest.mark.parametrize("p", SHAPES, ids=lambda p: p.sekil)
def test_reader_reads_every_riser_at_1mm(tmp_path, p, kind):
    truth = uret(p)
    raw, f = tmp_path / "raw.dxf", tmp_path / "plan.dxf"
    dxf_yaz(truth, raw, birim_metre=1000.0 if kind == "units_mm" else 100.0)
    deg = _perturb(raw, f, kind, random.Random(100))
    got, q = _read(f, p)
    assert not [s for s in q if s.ne == "merdiven yönü"]
    err = _riser_error(truth, got, deg)
    assert err is not None and err <= 1.0, err
    # riser lines are not wall faces: line pairing would turn risers 280 mm apart into "walls" inside the well
    for k in got.katlar:
        for md in k.merdivenler:
            well = shapely_e(md.prizma.taban).buffer(-1.0)
            assert not [d.id for d in k.duvarlar if shapely_e(d.prizma.taban).intersects(well)]


def test_direction_comes_from_the_step_numbers(tmp_path):
    truth = uret(REC)
    for k in truth.katlar:                     # the same flight rising the other way (-x)
        for md in k.merdivenler:
            md.rihtlar = md.rihtlar[::-1]
    dxf_yaz(truth, tmp_path / "plan.dxf")
    got, _ = _read(tmp_path / "plan.dxf", REC)
    assert _riser_error(truth, got, 0.0) == 0.0
    assert got.katlar[0].merdivenler[0].rihtlar[0].a.x > got.katlar[0].merdivenler[0].rihtlar[-1].a.x


def test_without_step_numbers_the_direction_is_a_question(tmp_path):
    dxf_yaz(uret(REC), tmp_path / "raw.dxf")
    doc = ezdxf.readfile(str(tmp_path / "raw.dxf"))
    for e in list(doc.modelspace().query("TEXT")):
        if e.dxf.layer == "MERDIVEN":
            doc.modelspace().delete_entity(e)
    doc.saveas(str(tmp_path / "plan.dxf"))
    got, q = _read(tmp_path / "plan.dxf", REC)
    assert sum(s.ne == "merdiven yönü" for s in q) == 2            # storeys 0 and 1 have a flight
    md = got.katlar[0].merdivenler[0]
    assert md.rihtlar is None and md.riht_yukseklik is None        # no silent choice: only the well is modelled


def test_step_numbers_are_not_room_names(tmp_path):
    p = Parametre(sekil="dikdortgen", govde=(12000, 9000), kat_sayisi=2, mahal_sayisi=1, merdiven=(16, 280.0, 1000.0))
    dxf_yaz(uret(p), tmp_path / "plan.dxf")
    got, q = _read(tmp_path / "plan.dxf", p)
    assert [m.ad for m in got.katlar[0].mahaller] == ["SALON"]
    assert not [s for s in q if s.ne == "mahal sınırı"]


# --- section + independent audit ---------------------------------------------------------------------------------

def _run(tmp_path, p=REC):
    plan = tmp_path / "plan.dxf"
    dxf_yaz(uret(p), plan)
    pipeline.run(plan, tmp_path / "out", proje=_proje(p), denizlik_m=0.9)
    model = json.loads((tmp_path / "out" / "model.json").read_text(encoding="utf-8"))
    return plan, tmp_path / "out" / "10_section_C-C.dxf", model


def _audit(plan, sec, p=REC):
    from bina.sema import Bina
    b, _ = _read(plan, p)
    hat = pipeline._section_lines(b)["C"]
    bands = [(k.kot, k.kot + k.yukseklik) for k in b.katlar]
    return kesit_denetle(plan, sec, ((hat.a.x, hat.a.y), (hat.b.x, hat.b.y)), bands, S), b, Bina


@pytest.mark.parametrize("p", SHAPES, ids=lambda p: p.sekil)
def test_section_along_the_flight_passes_the_audit(tmp_path, p):
    plan, sec, _ = _run(tmp_path, p)
    a = json.loads((tmp_path / "out" / "AUDIT.json").read_text(encoding="utf-8"))["section_C"]
    assert a["ok"], a["problems"]
    n = p.merdiven[0]
    flights = [b for b in a["bands"] if b["risers_plan"]]
    assert len(flights) == p.kat_sayisi - 1                         # not vacuous: every flight was cut and counted
    assert all(b["risers_plan"] == b["risers_section"] == n for b in flights)


def _stair_lines(doc):
    lay = katman(S, "kesit", "merdiven")[0]
    return [e for e in doc.modelspace().query("LWPOLYLINE") if e.dxf.layer == lay and not e.closed and len(e) > 2]


def _mutate_section(sec, fn):
    doc = ezdxf.readfile(str(sec))
    fn(doc, _stair_lines(doc))
    doc.saveas(str(sec))


def test_audit_catches_a_riser_moved_by_5_mm(tmp_path):
    plan, sec, _ = _run(tmp_path)

    def move(doc, lines):
        pts = list(lines[0].get_points("xy"))
        pts[2] = (pts[2][0] + 0.5, pts[2][1]); pts[3] = (pts[3][0] + 0.5, pts[3][1])   # riser 1, 0.5 cm = 5 mm
        lines[0].set_points(pts, format="xy")
    _mutate_section(sec, move)
    r, _, _ = _audit(plan, sec)
    assert not r.ok and any("has no section riser" in s for s in r.problems)


def test_audit_catches_a_missing_flight(tmp_path):
    plan, sec, _ = _run(tmp_path)
    _mutate_section(sec, lambda doc, lines: doc.modelspace().delete_entity(lines[0]))
    r, _, _ = _audit(plan, sec)
    assert not r.ok and any("risers along the cut" in s for s in r.problems)


def test_audit_catches_a_riser_missing_from_the_plan(tmp_path):
    plan, sec, _ = _run(tmp_path)
    doc = ezdxf.readfile(str(plan))
    risers = sorted((e for e in doc.modelspace().query("LINE") if e.dxf.layer == "MERDIVEN"), key=lambda e: e.dxf.start.x)
    doc.modelspace().delete_entity(risers[-1])                     # last riser of the first sheet's flight
    doc.saveas(str(plan))
    r, _, _ = _audit(plan, sec)
    assert not r.ok


def test_audit_catches_wrong_riser_heights(tmp_path):
    plan, sec, model = _run(tmp_path)
    from bina.sema import Bina
    b = Bina.model_validate(model)
    for k in b.katlar:
        for md in k.merdivenler:
            md.riht_yukseklik = md.riht_yukseklik * 0.97           # 16 x 169.75 mm: short of the floor above
    hat = pipeline._section_lines(b)["C"]
    kesit_dxf(b, hat, "C", S, sec)
    r, _, _ = _audit(plan, sec)
    assert not r.ok and any("high" in s or "floor above" in s for s in r.problems)


def test_audit_catches_a_flight_rising_the_wrong_way(tmp_path):
    plan, sec, model = _run(tmp_path)
    from bina.sema import Bina
    b = Bina.model_validate(model)
    for k in b.katlar:
        for md in k.merdivenler:
            md.rihtlar = md.rihtlar[::-1]                          # same riser lines, numbers read the other way
    kesit_dxf(b, pipeline._section_lines(b)["C"], "C", S, sec)
    r, _, _ = _audit(plan, sec)
    assert not r.ok and any("wrong way" in s for s in r.problems)


# --- section geometry ---------------------------------------------------------------------------------------------

def test_profile_steps_follow_the_plan(tmp_path):
    b = uret(REC)
    md = b.katlar[0].merdivenler[0]
    y = (md.rihtlar[0].a.y + md.rihtlar[0].b.y) / 2
    hat = Hat(a=Nokta2(x=-2000, y=y), b=Nokta2(x=14000, y=y))
    ogeler, bilgi = kesit_ogeleri(b, hat, S)
    step = next(o for o in ogeler if o.katman == "merdiven" and o.kat_no == 0 and len(o.cokgen) > 2)
    risers = [(p[0], q[1] - p[1]) for p, q in zip(step.cokgen, step.cokgen[1:]) if p[0] == q[0]]
    u0 = bilgi["u_kaydirma_mm"]
    assert [u for u, _ in risers] == [hat.u(r.a) - u0 for r in md.rihtlar]
    assert all(abs(h - REC.kat_yukseklik / REC.merdiven[0]) < 0.05 for _, h in risers)
    assert step.cokgen[-1][1] == pytest.approx(REC.kat_yukseklik)


def test_cut_across_the_flight_shows_one_tread(tmp_path):
    b = uret(REC)
    md = b.katlar[0].merdivenler[0]
    x = (md.rihtlar[5].a.x + md.rihtlar[6].a.x) / 2                 # between riser 5 and 6: on tread 6
    hat = Hat(a=Nokta2(x=x, y=-2000), b=Nokta2(x=x, y=11000))
    ogeler, _ = kesit_ogeleri(b, hat, S)
    cut = [o for o in ogeler if o.katman == "merdiven" and o.kat_no == 0]
    assert len(cut) == 1 and cut[0].kapali
    h = REC.kat_yukseklik / REC.merdiven[0]
    assert max(z for _, z in cut[0].cokgen) == pytest.approx(6 * h)


def test_rotating_the_building_keeps_the_profile():
    b = uret(REC)
    md = b.katlar[0].merdivenler[0]
    y = (md.rihtlar[0].a.y + md.rihtlar[0].b.y) / 2
    hat = Hat(a=Nokta2(x=-2000, y=y), b=Nokta2(x=14000, y=y))
    r = math.radians(30)

    def rot(x, y):
        return Nokta2(x=x * math.cos(r) - y * math.sin(r), y=x * math.sin(r) + y * math.cos(r))
    b2 = dondur(b, 30)
    hat2 = Hat(a=rot(hat.a.x, hat.a.y), b=rot(hat.b.x, hat.b.y))
    prof = [o.cokgen for o in kesit_ogeleri(b, hat, S)[0] if o.katman == "merdiven"]
    prof2 = [o.cokgen for o in kesit_ogeleri(b2, hat2, S)[0] if o.katman == "merdiven"]
    assert len(prof) == len(prof2) == 4                             # step line + soffit, storeys 0 and 1
    for p1, p2 in zip(prof, prof2):
        assert max(abs(a - c) + abs(bz - d) for (a, bz), (c, d) in zip(p1, p2)) <= 0.2


@pytest.mark.parametrize("kind", ["clutter", "broken_walls"])
def test_audit_counts_risers_through_other_lines(tmp_path, kind):
    """Grid lines and door leaves cross the cut between risers; the audit must skip them, not split the flight."""
    p = SHAPES[1]
    dxf_yaz(uret(p), tmp_path / "raw.dxf")
    _perturb(tmp_path / "raw.dxf", tmp_path / "plan.dxf", kind, random.Random(101))
    pipeline.run(tmp_path / "plan.dxf", tmp_path / "out", proje=_proje(p), denizlik_m=0.9)
    a = json.loads((tmp_path / "out" / "AUDIT.json").read_text(encoding="utf-8"))["section_C"]
    flights = [b for b in a["bands"] if b["risers_plan"] or b["risers_section"]]
    assert flights and all(b["risers_plan"] == b["risers_section"] == p.merdiven[0] for b in flights), flights


def test_flight_behind_the_line_is_seen_as_its_profile():
    b = uret(REC)
    hat = Hat(a=Nokta2(x=-2000, y=300), b=Nokta2(x=14000, y=300))   # parallel, beside the flight; it lies to the left
    ogeler, _ = kesit_ogeleri(b, hat, S)
    seen = [o for o in ogeler if o.eleman_id == b.katlar[0].merdivenler[0].id]
    assert seen and all(o.katman in ("arkada", "uzak") for o in seen)
    assert max(len(o.cokgen) for o in seen) >= 2 * REC.merdiven[0]   # stepped outline, not the well's box


def test_sections_A_and_B_do_not_move_for_a_stair():
    """C-C is added along the flight; A-A and B-B stay where they are without the stair (examples keep their cuts)."""
    with_stair = uret(REC)
    without = uret(Parametre(**{**REC.__dict__, "merdiven": None}))
    h1, h0 = pipeline._section_lines(with_stair), pipeline._section_lines(without)
    assert set(h1) == {"A", "B", "C"} and set(h0) == {"A", "B"}
    assert h1["A"] == h0["A"] and h1["B"] == h0["B"]
    md = with_stair.katlar[0].merdivenler[0]
    yc = sum((r.a.y + r.b.y) / 2 for r in md.rihtlar) / len(md.rihtlar)
    assert h1["C"].a.y == pytest.approx(yc) and h1["C"].b.y == pytest.approx(yc)


# --- real drafting habits (measured on real drafts: docs/benchmark/stairs-real-drafts.md) ------------------------

NOSING = 30.0      # mm; offices draw each step as a twin line: the tread's nosing, then the riser a few cm up the flight


@pytest.mark.parametrize("kind", ["none", "units_mm", "rot_30", "jitter_0.5", "clutter"])
@pytest.mark.parametrize("p", SHAPES, ids=lambda p: p.sekil)
def test_nosing_twins_read_as_one_riser_each_at_1mm(tmp_path, p, kind):
    truth = uret(p)
    raw, f = tmp_path / "raw.dxf", tmp_path / "plan.dxf"
    dxf_yaz(truth, raw, birim_metre=1000.0 if kind == "units_mm" else 100.0, burun_mm=NOSING)
    deg = _perturb(raw, f, kind, random.Random(100))
    got, q = _read(f, p)
    assert got is not None, [s.ayrinti for s in q]                 # before: 3 cm "walls" broke the unit, no model
    assert not [s for s in q if s.ne.startswith("merdiven")]
    err = _riser_error(truth, got, deg)
    assert err is not None and err <= 1.0, err                      # the riser line, not the nosing 30 mm below it
    for k in got.katlar:
        for md in k.merdivenler:
            well = shapely_e(md.prizma.taban).buffer(-1.0)
            assert not [d.id for d in k.duvarlar if shapely_e(d.prizma.taban).intersects(well)]


def _nosing_plan(tmp_path, reverse, reorder):
    """A twin-line draft; reverse: the flight rises along -x; reorder: the stair LINEs stored in the opposite order
    (which line of a twin the reader meets first must not decide which one is the riser)."""
    truth = uret(REC)
    if reverse:
        for k in truth.katlar:
            for md in k.merdivenler:
                md.rihtlar = md.rihtlar[::-1]
    plan = tmp_path / "plan.dxf"
    dxf_yaz(truth, plan, burun_mm=NOSING)
    if reorder:
        doc = ezdxf.readfile(str(plan))
        msp = doc.modelspace()
        ls = [e for e in msp.query("LINE") if e.dxf.layer == "MERDIVEN"]
        ends = [((e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)) for e in ls]
        for e in ls:
            msp.delete_entity(e)
        for a, b in reversed(ends):
            msp.add_line(a, b, dxfattribs={"layer": "MERDIVEN"})
        doc.saveas(str(plan))
    return truth, plan


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("reorder", [False, True])
def test_nosing_twin_whichever_way_and_order(tmp_path, reverse, reorder):
    truth, plan = _nosing_plan(tmp_path, reverse, reorder)
    got, _ = _read(plan, REC)
    assert _riser_error(truth, got, 0.0) <= 1e-6
    pipeline.run(plan, tmp_path / "out", proje=_proje(REC), denizlik_m=0.9)
    a = json.loads((tmp_path / "out" / "AUDIT.json").read_text(encoding="utf-8"))["section_C"]
    assert a["ok"], a["problems"]


def test_nosing_twins_without_numbers_are_one_flight_and_a_question(tmp_path):
    dxf_yaz(uret(REC), tmp_path / "raw.dxf", burun_mm=NOSING)
    doc = ezdxf.readfile(str(tmp_path / "raw.dxf"))
    for e in list(doc.modelspace().query("TEXT")):
        if e.dxf.layer == "MERDIVEN":
            doc.modelspace().delete_entity(e)
    doc.saveas(str(tmp_path / "plan.dxf"))
    got, q = _read(tmp_path / "plan.dxf", REC)
    assert sum(s.ne == "merdiven yönü" for s in q) == 2
    assert [len(k.merdivenler) for k in got.katlar] == [1, 1, 0]   # one flight per storey, not two lanes


def test_section_through_nosing_twins_passes_the_audit(tmp_path):
    plan = tmp_path / "plan.dxf"
    dxf_yaz(uret(REC), plan, burun_mm=NOSING)
    pipeline.run(plan, tmp_path / "out", proje=_proje(REC), denizlik_m=0.9)
    a = json.loads((tmp_path / "out" / "AUDIT.json").read_text(encoding="utf-8"))["section_C"]
    assert a["ok"], a["problems"]
    assert [b["risers_plan"] for b in a["bands"] if b["risers_plan"]] == [16, 16]


def test_audit_catches_risers_drawn_at_the_nosing(tmp_path):
    plan = tmp_path / "plan.dxf"
    dxf_yaz(uret(REC), plan, burun_mm=NOSING)
    pipeline.run(plan, tmp_path / "out", proje=_proje(REC), denizlik_m=0.9)
    from bina.sema import Bina
    b = Bina.model_validate(json.loads((tmp_path / "out" / "model.json").read_text(encoding="utf-8")))
    for k in b.katlar:
        for md in k.merdivenler:
            for r in md.rihtlar or []:                             # the flight rises along +x: nosing is 30 mm lower
                r.a, r.b = Nokta2(x=r.a.x - NOSING, y=r.a.y), Nokta2(x=r.b.x - NOSING, y=r.b.y)
    sec = tmp_path / "out" / "10_section_C-C.dxf"
    kesit_dxf(b, pipeline._section_lines(b)["C"], "C", S, sec)
    r, _, _ = _audit(plan, sec)
    assert not r.ok and any("has no section riser" in s for s in r.problems)


def _add_step_number(path, out, text, dx_mm):
    """Put a step-number TEXT dx_mm past the last number of the first sheet's flight."""
    doc = ezdxf.readfile(str(path))
    nums = [e for e in doc.modelspace().query("TEXT") if e.dxf.layer == "MERDIVEN"]
    last = max(nums, key=lambda e: int(e.dxf.text) * 1e6 - e.dxf.insert.x)   # "16" of the first sheet
    x, y = last.dxf.insert.x, last.dxf.insert.y
    doc.modelspace().add_text(text, dxfattribs={"layer": "MERDIVEN", "height": 12}).set_placement((x + dx_mm / 10, y))
    doc.saveas(str(out))


def test_a_stair_that_goes_on_past_the_straight_run_is_a_question(tmp_path):
    # winders or a landing and a second flight: the run is only part of the stair, storey / 16 would be a guess
    dxf_yaz(uret(REC), tmp_path / "raw.dxf")
    _add_step_number(tmp_path / "raw.dxf", tmp_path / "plan.dxf", "17", 400.0)
    got, q = _read(tmp_path / "plan.dxf", REC)
    assert sum(s.ne == "merdiven devamı" for s in q) == 1
    assert got.katlar[0].merdivenler[0].rihtlar is None and got.katlar[0].merdivenler[0].riht_yukseklik is None
    assert got.katlar[1].merdivenler[0].rihtlar is not None        # the other storey's flight is unaffected


def test_a_far_number_does_not_stop_the_flight(tmp_path):
    dxf_yaz(uret(REC), tmp_path / "raw.dxf")
    _add_step_number(tmp_path / "raw.dxf", tmp_path / "plan.dxf", "17", 3000.0)   # 3 m away: beyond 2 flight widths
    got, q = _read(tmp_path / "plan.dxf", REC)
    assert not [s for s in q if s.ne.startswith("merdiven")]
    assert got.katlar[0].merdivenler[0].rihtlar is not None


@pytest.mark.parametrize("n", [4, 11, 25])
def test_a_flight_whose_risers_cannot_climb_the_storey_is_a_question(tmp_path, n):
    # entrance steps, a split level, a run that is part of a longer stair: storey / N is not a riser height (seen on
    # real drafts: a numbered 4-step flight), so the reader asks instead of drawing 750 mm risers
    p = Parametre(sekil="dikdortgen", govde=(12000, 9000), kat_sayisi=2, merdiven=(n, 150.0 if n == 25 else 280.0, 1000.0))
    dxf_yaz(uret(p), tmp_path / "plan.dxf")
    got, q = _read(tmp_path / "plan.dxf", p)
    assert sum(s.ne == "merdiven rıht yüksekliği" for s in q) == 1
    md = got.katlar[0].merdivenler[0]
    assert md.rihtlar is None and md.riht_yukseklik is None


def test_numbers_anywhere_on_the_tread_count_and_numbers_beyond_its_ends_do_not(tmp_path):
    # offices write the step number at one end of the tread or on the walking line, not at its centre; a number
    # lying on the tread's line but beyond the flight (another drawing's label) is not on that tread
    dxf_yaz(uret(REC), tmp_path / "raw.dxf")
    doc = ezdxf.readfile(str(tmp_path / "raw.dxf"))
    msp = doc.modelspace()
    nums = [e for e in msp.query("TEXT") if e.dxf.layer == "MERDIVEN"]
    for e in nums:                                                  # every number moved to 0.1 m from a tread end
        e.set_placement((e.dxf.insert.x, e.dxf.insert.y - 40.0))
    one = min((e for e in nums if e.dxf.text == "1"), key=lambda e: e.dxf.insert.x)
    msp.add_text("7", dxfattribs={"layer": "MERDIVEN", "height": 12}).set_placement(
        (one.dxf.insert.x, one.dxf.insert.y + 300.0))                # on tread 1's line, 3 m past the flight's side
    doc.saveas(str(tmp_path / "plan.dxf"))
    got, q = _read(tmp_path / "plan.dxf", REC)
    assert not [s for s in q if s.ne.startswith("merdiven")]
    assert _riser_error(uret(REC), got, 0.0) == 0.0


def test_a_tread_holding_two_step_numbers_is_not_settled(tmp_path):
    # a second number on tread 1 (a label of another flight laid over it): which one counts is not in the drawing
    dxf_yaz(uret(REC), tmp_path / "raw.dxf")
    doc = ezdxf.readfile(str(tmp_path / "raw.dxf"))
    msp = doc.modelspace()
    one = min((e for e in msp.query("TEXT") if e.dxf.layer == "MERDIVEN" and e.dxf.text == "1"),
              key=lambda e: e.dxf.insert.x)
    msp.add_text("9", dxfattribs={"layer": "MERDIVEN", "height": 12}).set_placement(
        (one.dxf.insert.x, one.dxf.insert.y + 30.0))
    doc.saveas(str(tmp_path / "plan.dxf"))
    got, q = _read(tmp_path / "plan.dxf", REC)
    assert sum(s.ne == "merdiven yönü" for s in q) == 1
    assert got.katlar[0].merdivenler[0].rihtlar is None


# --- G4: riser lines drawn backwards, invalid well ---------------------------------------------------------------

def _backwards(tmp_path):
    """REC with every second riser LINE drawn from its other end, as drafters do."""
    dxf_yaz(uret(REC), tmp_path / "raw.dxf")
    doc = ezdxf.readfile(str(tmp_path / "raw.dxf"))
    risers = [e for e in doc.modelspace().query("LINE") if e.dxf.layer == "MERDIVEN"]
    for e in risers[1::2]:
        e.dxf.start, e.dxf.end = e.dxf.end, e.dxf.start
    doc.saveas(str(tmp_path / "plan.dxf"))
    return tmp_path / "plan.dxf"


def test_risers_drawn_backwards_give_a_valid_well_and_the_same_risers(tmp_path):
    """The well [first riser, last riser] was a zero-area bowtie when they were drawn opposite ways, and section
    generation crashed on it (G4, `GEOSException` in kesit())."""
    truth = uret(REC)
    got, _ = _read(_backwards(tmp_path), REC)
    for kt, kg in zip(truth.katlar, got.katlar):
        for a, b in zip(kt.merdivenler, kg.merdivenler):
            w = shapely_e(b.prizma.taban)
            assert w.is_valid and abs(w.area - shapely_e(a.prizma.taban).area) < 1.0
    assert _riser_error(truth, got, 0.0) == 0.0


def test_section_along_a_backwards_drawn_flight(tmp_path):
    plan = _backwards(tmp_path)
    pipeline.run(plan, tmp_path / "out", proje=_proje(REC), denizlik_m=0.9)
    a = json.loads((tmp_path / "out" / "AUDIT.json").read_text(encoding="utf-8"))
    assert a["section_C"]["ok"], a["section_C"]


def test_an_invalid_base_is_a_question_not_a_crash(tmp_path):
    """Whatever the reader hands over, an element with an invalid base is not modelled: one question, and the
    pipeline runs on (G4). Here the well of storey 0 is made a bowtie in the reader's output."""
    from bina.degismez import kontrol
    dxf_yaz(uret(REC), tmp_path / "plan.dxf")
    r = oku(tmp_path / "plan.dxf", denizlik_m=0.9)
    kv = r.sozluk["kat"][0]["merdiven_kova"][0]
    s = kv["sinir"]
    kv["sinir"] = [s[0], s[1], s[3], s[2]]
    b, q = cevir(r.sozluk, proje=_proje(REC), ad="t")
    assert [x.ne for x in q if x.nerede.startswith("kat0:")] == ["geçersiz taban"]
    assert not b.katlar[0].merdivenler and len(b.katlar[1].merdivenler) == 1
    assert not [i for i in kontrol(b) if i.kod == "D8_TABAN_GECERLI"]
