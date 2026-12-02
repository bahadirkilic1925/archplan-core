"""The adapted four-storey example: the draft read against its design (examples/turev_ev/design.json)."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from algi.okuma.dxf_okuyucu import oku  # noqa: E402
from examples.turev_ev import tasarim  # noqa: E402
from pipeline import run  # noqa: E402


@pytest.fixture(scope="module")
def draft(tmp_path_factory):
    return tasarim.yaz(tmp_path_factory.mktemp("turev") / "taslak.dxf")


def test_every_storey_read_as_designed_without_questions(draft):
    r = oku(draft, denizlik_m=tasarim.SILL_M)
    assert r.sorular == []
    assert len(r.sozluk["kat"]) == len(tasarim.DESIGN["storeys"]) == 4
    for st, k in zip(tasarim.DESIGN["storeys"], r.sozluk["kat"]):
        assert (len(k["duvar_govde"]), len(k["kolon"]), len(k["bosluk"])) == \
               (len(st["walls"]), len(st["columns"]), len(st["openings"]))
        assert sorted(b["ad"]["deger"] for b in k["bolge"]) == sorted(r_["name"] for r_ in st["rooms"])
        assert all(b["genislik_kaynak"] == "etiket+geometri" for b in k["bosluk"])
    for k in r.sozluk["kat"][1:]:
        assert k["oteleme"]["kaynak"].startswith("kolon izi")


def test_rectangular_columns_and_wall_stubs_are_told_apart(draft):
    """30x60 columns between 20 cm walls are columns; nothing is left unclassified."""
    r = oku(draft, denizlik_m=tasarim.SILL_M)
    assert r.rapor["siniflanamayan"] == 0
    longs = sorted(round(c["uzun_cm"]) for c in r.sozluk["kat"][0]["kolon"])
    assert max(longs) >= 550


def test_pipeline_sections_pass_the_independent_audit(draft, tmp_path):
    s = run(draft, tmp_path / "out", proje=tasarim.DECLARATION, denizlik_m=tasarim.SILL_M)
    assert s["independent_audit"]["section_A"].startswith("PASS")
    assert s["independent_audit"]["section_B"].startswith("PASS")
    assert s["questions"] == 0 and s["ifc_errors"] == 0
    assert s["dimension_audit"].startswith("PASS"), s["dimension_audit"]


def test_opening_schedule_equals_the_design(draft, tmp_path):
    """P7: the door/window schedule of the read model, type by type and storey by storey, equals design.json
    (width = the design rectangle's long side: every opening is wider than its 200 mm wall)."""
    import collections

    from bina.sema import Bina
    from turet.liste import opening_schedule
    s = run(draft, tmp_path / "out", proje=tasarim.DECLARATION, denizlik_m=tasarim.SILL_M)
    b = Bina.model_validate(json.loads((tmp_path / "out" / "model.json").read_text(encoding="utf-8")))
    sill = round(tasarim.SILL_M * 1000)
    want = collections.Counter()
    for n, st in enumerate(tasarim.DESIGN["storeys"]):
        for o in st["openings"]:
            x0, y0, x1, y1 = o["rect"]
            kind = {"kapi": "door", "pencere": "window"}[o["kind"]]
            want[(kind, max(x1 - x0, y1 - y0), o["height"], 0 if kind == "door" else sill, n)] += 1
    got = collections.Counter()
    for t in opening_schedule(b):
        for n, c in t.per_storey.items():
            got[(t.kind, t.width_mm, t.height_mm, t.sill_mm, n)] += c
    assert got == want
    assert s["schedules"]["openings"] == sum(want.values())
    assert (tmp_path / "out" / "50_opening_schedule.csv").exists() and (tmp_path / "out" / "50_schedules.dxf").exists()
