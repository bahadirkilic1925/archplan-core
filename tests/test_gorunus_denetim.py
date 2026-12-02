"""V1: the elevation audit compares the openings drawn on each facade FILE with the raw plan, at 1 mm.
Mutation tests: a window shifted by 5 mm, a hidden window that is drawn, a deleted window."""
import copy
import json
import shutil

import ezdxf
import pytest

from dogrula.denetim import gorunus_denetle
from dogrula.sentetik.dxf_yaz import dxf_yaz
from dogrula.sentetik.uretici import uret
from pipeline import run
from tests.test_dxf_okuyucu import CASES
from turet.gorunus import gorunus_dxf, gorunus_hat
from turet.stil import katman, yukle
from bina.sema import Bina

STIL = yukle()
GLAZ = katman(STIL, "gorunus", "dograma")[0]


@pytest.fixture(scope="module", params=range(len(CASES)), ids=lambda i: f"{CASES[i].sekil}-{i}")
def case(request, tmp_path_factory):
    p = CASES[request.param]
    d = tmp_path_factory.mktemp("v1")
    plan = d / "plan.dxf"
    dxf_yaz(uret(p), plan)
    run(plan, d / "out", proje={"kat_yuksekligi": p.kat_yukseklik / 1000, "subasman": 0.0, "kademe": p.kademe > 0},
        denizlik_m=p.pencere[2] / 1000)
    b = Bina.model_validate(json.loads((d / "out" / "model.json").read_text(encoding="utf-8")))
    return plan, d / "out", b


def _audit(plan, elev, b, yon):
    h = gorunus_hat(b, yon)
    return gorunus_denetle(plan, elev, ((h.a.x, h.a.y), (h.b.x, h.b.y)), [(k.kot, k.kot + k.yukseklik) for k in b.katlar], STIL)


def test_all_facades_pass_on_every_demo_shape(case):
    _, out, _ = case
    a = json.loads((out / "AUDIT.json").read_text(encoding="utf-8"))
    for yon in ("on", "arka", "sag", "sol"):
        assert a[f"elevation_{yon}"]["ok"], (yon, a[f"elevation_{yon}"]["problems"])


def test_a_window_shifted_by_5_mm_fails(case, tmp_path):
    plan, out, b = case
    m = tmp_path / "m.dxf"
    shutil.copy(out / "20_elevation_on.dxf", m)
    doc = ezdxf.readfile(str(m))
    e = next(e for e in doc.modelspace().query("LWPOLYLINE") if e.dxf.layer == GLAZ)
    e.set_points([(x + 0.5, y) for x, y in e.get_points("xy")], format="xy")     # cm file: 0.5 = 5 mm
    doc.saveas(str(m))
    a = _audit(plan, m, b, "on")
    assert not a.ok and any("within" in p for p in a.problems)


def test_a_deleted_window_fails(case, tmp_path):
    plan, out, b = case
    m = tmp_path / "m.dxf"
    shutil.copy(out / "20_elevation_on.dxf", m)
    doc = ezdxf.readfile(str(m))
    doc.modelspace().delete_entity(next(e for e in doc.modelspace().query("LWPOLYLINE") if e.dxf.layer == GLAZ))
    doc.saveas(str(m))
    assert not _audit(plan, m, b, "on").ok


def test_a_hidden_window_that_is_drawn_fails(case, tmp_path):
    """The generator with its hiding rule switched off draws the openings behind the front walls too."""
    plan, out, b = case
    st = copy.deepcopy(STIL)
    st["gorunus"]["ortulme_orani"] = 1.0
    m = tmp_path / "m.dxf"
    hidden_drawn = gorunus_dxf(b, "on", st, m)
    normal = gorunus_dxf(b, "on", STIL, tmp_path / "n.dxf")
    drawn = lambda i: i["dograma"] + i["dograma_arkada"]
    assert drawn(hidden_drawn) > drawn(normal)      # the mutation really draws windows behind the front walls
    a = _audit(plan, m, b, "on")
    assert not a.ok
