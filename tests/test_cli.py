import json

from cli import main


def test_cli_demo_and_run(tmp_path):
    assert main(["demo", "--shape", "L", "--storeys", "2", "--out", str(tmp_path / "d")]) == 0
    s = json.loads((tmp_path / "d" / "summary.json").read_text(encoding="utf-8"))
    assert s["model"] and s["ifc_errors"] == 0 and all(v.startswith("PASS") for v in s["independent_audit"].values())
    # the same pipeline on the produced draft, through the generic `run` command
    assert main(["run", str(tmp_path / "d" / "00_draft_plan.dxf"), "--out", str(tmp_path / "r"), "--sill", "0.9"]) == 0
    assert (tmp_path / "r" / "40_model.ifc").exists() and (tmp_path / "r" / "QUESTIONS.md").exists()
