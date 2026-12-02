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
