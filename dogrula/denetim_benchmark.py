"""Audit benchmark: do the independent audits pass on correct output, whatever the draft's wall drafting style?

    python -m dogrula.denetim_benchmark --n 30 --seed 7 --out docs/benchmark

For every case a random synthetic building is written to DXF, perturbed like the main benchmark (dogrula/benchmark.py),
and the FULL chain runs on it: reader -> model -> sections, elevations, roof plan -> independent audits. A case counts
per audit channel (section, elevation, roof plan, dimensions). The output is correct by construction only where the
reader is (the main benchmark checks that at 1 mm), so a FAIL here is either a reader error the audit caught or an
instrument defect of the audit; failures are listed with their problems for that triage.
"""
from __future__ import annotations

import argparse
import json
import random
import tempfile
import time
from collections import Counter
from pathlib import Path

from dogrula.benchmark import _perturb, random_parametre
from dogrula.sentetik.dxf_yaz import dxf_yaz
from dogrula.sentetik.uretici import uret

ROWS = ["none", "line_pairs", "broken_walls", "clutter", "messy"]
CHANNELS = ["section", "elevation", "roof", "dimensions"]


def run_row(kind: str, n: int, seed: int, tmp: Path, cases: range | None = None) -> dict:
    import pipeline
    rng = random.Random(seed)
    ok: Counter = Counter()
    tot: Counter = Counter()
    fails: list[dict] = []
    other: Counter = Counter()
    t0 = time.perf_counter()
    for i in range(n):
        p = random_parametre(rng)
        raw, f = tmp / f"{kind}-{i}-raw.dxf", tmp / f"{kind}-{i}.dxf"
        dxf_yaz(uret(p), raw, birim_metre=100.0)
        _perturb(raw, f, kind, rng)
        proje = {"kat_yuksekligi": p.kat_yukseklik / 1000.0, "subasman": 0.0, "kademe": p.kademe > 0}
        out = tmp / f"{kind}-{i}"
        if cases is not None and i not in cases:   # drawn and perturbed anyway: the random stream stays the same
            continue
        try:
            s = pipeline.run(f, out, proje=proje, denizlik_m=p.pencere[2] / 1000.0)
        except Exception as e:   # a crash is a failure class, not a skipped case
            other[f"crash:{type(e).__name__}"] += 1
            fails.append({"case": i, "shape": p.sekil, "storeys": p.kat_sayisi, "crash": f"{type(e).__name__}: {e}"[:300]})
            continue
        if not s.get("model"):
            other["no_model"] += 1
            continue
        a = json.loads((out / "AUDIT.json").read_text(encoding="utf-8"))
        per: dict[str, bool] = {}
        probs: dict[str, list] = {}
        for k, v in a.items():
            if k == "dimensions":
                ch, good = "dimensions", all(x["ok"] for x in v.values())
                pr = [q for x in v.values() for q in x["problems"]]
            else:
                ch, good = k.split("_")[0], bool(v.get("ok"))
                pr = v.get("problems") or ([v["skipped"]] if "skipped" in v else [])
            per[ch] = per.get(ch, True) and good
            if not good:
                probs[k] = pr[:3]
        for ch, good in per.items():
            tot[ch] += 1
            ok[ch] += good
        if probs:
            fails.append({"case": i, "shape": p.sekil, "storeys": p.kat_sayisi, "problems": probs})
    return {"row": kind, "n": n, "seed": seed, "pass": {c: ok[c] for c in CHANNELS}, "of": {c: tot[c] for c in CHANNELS},
            "no_audit": dict(other), "failures": fails, "seconds": round(time.perf_counter() - t0, 1)}


def table(rows: list[dict]) -> str:
    out = ["| row | n | " + " | ".join(CHANNELS) + " | no model / crash |", "|---|---|" + "---|" * len(CHANNELS) + "---|"]
    for r in rows:
        cells = [f"{r['pass'][c]} / {r['of'][c]}" for c in CHANNELS]
        out.append(f"| `{r['row']}` | {r['n']} | " + " | ".join(cells) + f" | {sum(r['no_audit'].values())} |")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--rows", nargs="*", default=ROWS)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--cases", type=int, nargs=2, metavar=("FROM", "TO"),
                    help="run only cases FROM <= i < TO (a long row in slices; the cases are the same as in a full run)")
    a = ap.parse_args(argv)
    rows = []
    with tempfile.TemporaryDirectory() as d:
        for k in a.rows:
            r = run_row(k, a.n, a.seed, Path(d), range(*a.cases) if a.cases else None)
            print(json.dumps({x: r[x] for x in ("row", "pass", "of", "no_audit", "seconds")}), flush=True)
            for f in r["failures"]:
                print("  ", json.dumps(f, ensure_ascii=False), flush=True)
            rows.append(r)
    print(table(rows))
    if a.out:
        a.out.mkdir(parents=True, exist_ok=True)
        (a.out / "audits.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
