"""Rows seed their own generator, so single-row runs merged with --merge equal one run of both rows."""
import json
import subprocess
import sys


def _run(*args):
    subprocess.run([sys.executable, "-m", "dogrula.benchmark", "--n", "2", "--seed", "3", *args], check=True,
                   capture_output=True)


def test_merge_equals_one_run(tmp_path):
    _run("--only", "none", "rot_30", "--out", str(tmp_path / "full"))
    _run("--only", "rot_30", "--out", str(tmp_path / "b"))
    _run("--only", "none", "--out", str(tmp_path / "a"))
    _run("--merge", str(tmp_path / "b"), str(tmp_path / "a"), "--out", str(tmp_path / "m"))
    full = json.loads((tmp_path / "full" / "results.json").read_text(encoding="utf-8"))
    merged = json.loads((tmp_path / "m" / "results.json").read_text(encoding="utf-8"))
    strip = lambda rows: [{k: v for k, v in r.items() if k != "seconds_per_case"} for r in rows]
    assert strip(merged["rows"]) == strip(full["rows"])
    assert [r["perturbation"] for r in merged["rows"]] == ["none", "rot_30"]   # canonical order, not argument order
