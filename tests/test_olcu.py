"""G2: dimensions on sections and elevations, and the audit that re-measures them from the drawn geometry.
The mutation tests show the audit fails when a dimension lies, points at nothing or a chain link is missing."""
import shutil

import ezdxf
import pytest

from dogrula.olcu_denetim import olcu_denetle
from examples.kurgu_ev import tasarim
from pipeline import run
from turet.stil import katman, yukle

STIL = yukle()
DIMS = katman(STIL, "kesit", "olcu")[0]
BODY_SEC = {katman(STIL, "kesit", "kesilen_duvar")[0], katman(STIL, "kesit", "kesilen_kolon")[0]}


@pytest.fixture(scope="module")
def out(tmp_path_factory):
    d = tmp_path_factory.mktemp("g2")
    s = run(tasarim.yaz(d / "taslak.dxf"), d / "out", proje=tasarim.DECLARATION, denizlik_m=tasarim.SILL_M)
    assert s["dimension_audit"].startswith("PASS"), s["dimension_audit"]
    return d / "out"


def _audit(f):
    return olcu_denetle(f, DIMS, BODY_SEC)


def test_every_drawing_has_dimensions_and_passes(out):
    import json
    a = json.loads((out / "AUDIT.json").read_text(encoding="utf-8"))["dimensions"]
    assert set(a) == {"10_section_A-A", "10_section_B-B", "10_section_C-C", "20_elevation_on", "20_elevation_arka",
                      "20_elevation_sag", "20_elevation_sol"}
    for name, v in a.items():
        assert v["ok"] and v["n"] >= 4 and v["max_dev_mm"] <= 1.0, (name, v)


def test_section_shows_storey_heights_and_overall(out):
    doc = ezdxf.readfile(str(out / "10_section_A-A.dxf"))
    vals = sorted(round(e.get_measurement() * 10) for e in doc.modelspace().query("DIMENSION"))   # mm
    for k in (450, 3000, 3000):   # plinth 0.45, storey height 3.0 (declared)
        assert k in vals
    assert vals.count(3000) == 2


def _mutate(src, dst, fn):
    shutil.copy(src, dst)
    doc = ezdxf.readfile(str(dst))
    fn(doc)
    doc.saveas(str(dst))
    return dst


def test_audit_fails_when_the_text_lies(out, tmp_path):
    def lie(doc):
        e = next(iter(doc.modelspace().query("DIMENSION")))
        for t in doc.blocks.get(e.dxf.geometry):
            if t.dxftype() == "MTEXT":
                t.text = "301"
    a = _audit(_mutate(out / "10_section_A-A.dxf", tmp_path / "m.dxf", lie))
    assert not a.ok and any("text" in p for p in a.problems)


def test_audit_fails_when_a_dimension_points_at_nothing(out, tmp_path):
    def shift(doc):   # move one chain dimension's upper point 5 mm up: no drawn vertex there
        e = sorted(doc.modelspace().query("DIMENSION"), key=lambda e: e.get_measurement())[1]
        x, y, z = e.dxf.defpoint3
        e.dxf.defpoint3 = (x, y + 0.5, z)
    a = _audit(_mutate(out / "10_section_A-A.dxf", tmp_path / "m.dxf", shift))
    assert not a.ok and any("drawn vertex" in p for p in a.problems)


def test_audit_fails_when_a_chain_link_is_missing(out, tmp_path):
    def drop(doc):
        e = sorted(doc.modelspace().query("DIMENSION"), key=lambda e: e.get_measurement())[0]
        doc.modelspace().delete_entity(e)
    a = _audit(_mutate(out / "10_section_A-A.dxf", tmp_path / "m.dxf", drop))
    assert not a.ok and any("chain" in p for p in a.problems)


def test_audit_fails_when_the_building_is_drawn_wider(out, tmp_path):
    def widen(doc):   # the body grows by 5 mm on the right; the width dimension does not
        msp = doc.modelspace()
        xmax = max(x for e in msp.query("LWPOLYLINE") if e.dxf.layer in BODY_SEC for x, _ in e.get_points("xy"))
        for e in msp.query("LWPOLYLINE"):
            if e.dxf.layer in BODY_SEC:
                e.set_points([(x + 0.5 if abs(x - xmax) < 1e-6 else x, y) for x, y in e.get_points("xy")], format="xy")
    a = _audit(_mutate(out / "10_section_A-A.dxf", tmp_path / "m.dxf", widen))
    assert not a.ok and any("width" in p for p in a.problems)


@pytest.mark.parametrize("sekil", ["dikdortgen", "U"])
def test_dimensions_pass_without_a_plinth(sekil, tmp_path):
    """With no plinth (demo: subasman 0) the ground slab is drawn below +-0.00. The storey chain must start at the
    lowest drawn level like the overall height does (found by the audit on the U demo: chain from 0, overall from
    -120 mm, the chain 120 mm short)."""
    import json

    import demo
    rc = demo.main(["--sekil", sekil, "--katlar", "3", "--out", str(tmp_path)])
    s = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert s["dimension_audit"].startswith("PASS"), s["dimension_audit"]
    assert rc == 0   # the demo exits non-zero when any audit fails (CI relies on it)
