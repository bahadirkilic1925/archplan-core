"""V2: the eaves outline in the roof-plan FILE against the raw plan's top-storey outline offset by the declared eaves,
at 1 mm. Mutations: eaves moved 5 mm, eaves drawn 5 mm wider, and a roof put on the wrong storey's outline."""
import json
import shutil

import ezdxf
import pytest

from bina.sema import Bina
from dogrula.denetim import cati_denetle
from dogrula.sentetik.dxf_yaz import dxf_yaz
from dogrula.sentetik.uretici import uret
from pipeline import run
from tests.test_dxf_okuyucu import CASES
from turet.stil import katman, yukle

STIL = yukle()
GUTR = katman(STIL, "cati_plani", "oluk")[0]
EAVES_MM = 600.0


@pytest.fixture(scope="module", params=range(len(CASES)), ids=lambda i: f"{CASES[i].sekil}-{i}")
def case(request, tmp_path_factory):
    p = CASES[request.param]
    d = tmp_path_factory.mktemp("v2")
    plan = d / "plan.dxf"
    dxf_yaz(uret(p), plan)
    run(plan, d / "out", proje={"kat_yuksekligi": p.kat_yukseklik / 1000, "subasman": 0.0, "kademe": p.kademe > 0,
                                "sacak_genisligi": EAVES_MM / 1000}, denizlik_m=p.pencere[2] / 1000)
    return p, plan, d / "out"


def test_roof_plan_passes_on_every_demo_shape(case):
    _, _, out = case
    a = json.loads((out / "AUDIT.json").read_text(encoding="utf-8"))["roof_plan"]
    assert a["ok"], a["problems"]


def _mutated(out, tmp_path, fn):
    m = tmp_path / "roof.dxf"
    shutil.copy(out / "30_roof_plan.dxf", m)
    doc = ezdxf.readfile(str(m))
    for e in doc.modelspace().query("LWPOLYLINE"):
        if e.dxf.layer == GUTR:
            fn(e)
    doc.saveas(str(m))
    return m


def test_eaves_moved_by_5_mm_fails(case, tmp_path):
    _, plan, out = case
    m = _mutated(out, tmp_path, lambda e: e.set_points([(x + 0.5, y) for x, y in e.get_points("xy")], format="xy"))
    assert not cati_denetle(plan, m, EAVES_MM, STIL).ok


def test_eaves_drawn_5_mm_wider_fails(case):
    _, plan, out = case
    assert not cati_denetle(plan, out / "30_roof_plan.dxf", EAVES_MM - 5.0, STIL).ok


def test_roof_on_the_wrong_storey_fails(case, tmp_path):
    """With a setback the top storey is smaller; a roof drawn over the ground floor's outline must fail."""
    p, plan, out = case
    if p.kademe <= 0:
        pytest.skip("no setback: every storey has the same outline")
    from bina.geometri.cokgen import shapely_e
    b = Bina.model_validate(json.loads((out / "model.json").read_text(encoding="utf-8")))
    g = shapely_e(b.katlar[0].dis_hat).buffer(EAVES_MM, join_style=2, mitre_limit=10.0)   # ground floor + eaves
    pts = [(x / 10.0, y / 10.0) for x, y in list(g.exterior.coords)[:-1]]                # mm -> cm file
    m = _mutated(out, tmp_path, lambda e: e.set_points(pts, format="xy"))
    assert not cati_denetle(plan, m, EAVES_MM, STIL).ok
