"""The English public API (`archplan`) is a thin layer: it must hand back exactly what the pipeline produces."""
import json

import pytest

import archplan
import pipeline
from dogrula.sentetik.dxf_yaz import dxf_yaz
from dogrula.sentetik.uretici import Parametre, uret

DECL = archplan.Declarations(storey_height_m=3.0, plinth_m=0.45, roof_pitch_pct=30, eaves_m=0.5)


@pytest.fixture(scope="module")
def case(tmp_path_factory):
    d = tmp_path_factory.mktemp("api")
    plan = d / "draft.dxf"
    dxf_yaz(uret(Parametre(sekil="L", govde=(12000.0, 9000.0), kanat=(5000.0, 4000.0), kat_sayisi=2,
                       kat_yukseklik=3000.0)), plan)
    summary = archplan.run(plan, d / "out", DECL, sill_m=0.9, name="api")
    return plan, d / "out", summary


def test_every_exported_name_resolves():
    for n in archplan.__all__:
        assert getattr(archplan, n) is not None, n


def test_declarations_map_to_the_pipeline_keys():
    assert DECL.to_internal() == {"kat_yuksekligi": 3.0, "subasman": 0.45, "cati_egimi": 30, "sacak_genisligi": 0.5}
    assert archplan.Declarations().to_internal() == {}
    assert archplan.Declarations(setback=True).to_internal() == {"kademe": True}
    assert archplan.DEFAULT_DECLARATIONS.to_internal() == pipeline.DEFAULT_DECLARATION


def test_run_passes_every_audit(case):
    _, _, s = case
    assert s["model"] and s["floors"] == 2
    assert all(v.startswith("PASS") for v in s["independent_audit"].values()), s["independent_audit"]
    assert s["dimension_audit"].startswith("PASS"), s["dimension_audit"]


def test_step_by_step_builds_the_same_model_as_run(case):
    plan, out, _ = case
    building, questions = archplan.build_model(archplan.read_plan(plan, sill_m=0.9), DECL, name="api")
    assert building is not None
    assert building.model_dump_json(indent=1) == (out / "model.json").read_text(encoding="utf-8")
    assert [k.yukseklik for k in building.katlar] == [3000.0, 3000.0]    # the declaration reached the model
    assert building.katlar[0].kot == 450.0


def test_schedules_and_ifc_through_the_api(case, tmp_path):
    plan, out, s = case
    building, _ = archplan.build_model(archplan.read_plan(plan, sill_m=0.9), DECL, name="api")
    sched = archplan.opening_schedule(building)
    assert sum(t.total for t in sched) == s["schedules"]["openings"]
    rooms, totals = archplan.area_table(building)
    assert len(rooms) == s["schedules"]["rooms"]
    counts = archplan.write_ifc(building, tmp_path / "m.ifc")
    assert counts and not archplan.check_ifc(tmp_path / "m.ifc").get("hata")


def test_audits_through_the_api_match_the_pipeline(case):
    plan, out, _ = case
    audit = json.loads((out / "AUDIT.json").read_text(encoding="utf-8"))
    style = archplan.load_style()
    building, _ = archplan.build_model(archplan.read_plan(plan, sill_m=0.9), DECL, name="api")
    bands = [(k.kot, k.kot + k.yukseklik) for k in building.katlar]
    h = pipeline._section_lines(building)["A"]
    a = archplan.audit_section(plan, out / "10_section_A-A.dxf", ((h.a.x, h.a.y), (h.b.x, h.b.y)), bands, style)
    assert a.ok and a.max_dev_mm == audit["section_A"]["max_dev_mm"]
    r = archplan.audit_roof_plan(plan, out / "30_roof_plan.dxf", 500.0, style)
    assert r.ok and r.max_dev_mm == audit["roof_plan"]["max_dev_mm"]
    from turet.stil import katman
    body = {katman(style, "kesit", "kesilen_duvar")[0], katman(style, "kesit", "kesilen_kolon")[0]}
    d = archplan.audit_dimensions(out / "10_section_A-A.dxf", katman(style, "kesit", "olcu")[0], body)
    assert d.ok and d.n == audit["dimensions"]["10_section_A-A"]["n"]
