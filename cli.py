"""archplan — command line.

  archplan run PLAN.dxf --out out/ [--storey-height 2.8] [--plinth 0] [--roof-pitch 33] [--eaves 0.6] [--sill 0.9]
  archplan demo [--shape T] [--storeys 2] --out out/
  archplan bench [--n 300] [--seed 7] --out docs/benchmark
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def _print(summary: dict) -> None:
    print(json.dumps(summary, indent=1, ensure_ascii=False, default=str))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="archplan", description="Draft floor-plan DXF -> building model -> drawing set + IFC")
    sub = ap.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="run the pipeline on a draft plan DXF")
    r.add_argument("plan", type=Path)
    r.add_argument("--out", type=Path, default=Path("out"))
    r.add_argument("--storey-height", type=float, help="declared storey height (m)")
    r.add_argument("--plinth", type=float, help="declared ground floor level above terrain (m)")
    r.add_argument("--roof-pitch", type=float, help="declared roof pitch (%%)")
    r.add_argument("--eaves", type=float, help="declared eaves width (m)")
    r.add_argument("--sill", type=float, help="declared window sill height (m); without it each window is a question")
    r.add_argument("--setback", action="store_true", help="declare that upper storeys are set back (default: stacked)")

    d = sub.add_parser("demo", help="generate a synthetic draft plan and run the pipeline on it")
    d.add_argument("--shape", choices=["dikdortgen", "L", "T", "U"], default="T")
    d.add_argument("--storeys", type=int, default=2)
    d.add_argument("--out", type=Path, default=Path("out"))

    b = sub.add_parser("bench", help="randomised round-trip benchmark with perturbations")
    b.add_argument("--n", type=int, default=300)
    b.add_argument("--seed", type=int, default=7)
    b.add_argument("--out", type=Path, default=Path("docs/benchmark"))
    b.add_argument("--strict", action="store_true", help="exit 1 if any case crashed")

    a = ap.parse_args(argv)
    if a.cmd == "run":
        from pipeline import run
        decl = {k: v for k, v in {"kat_yuksekligi": a.storey_height, "subasman": a.plinth, "cati_egimi": a.roof_pitch,
                                  "sacak_genisligi": a.eaves}.items() if v is not None}
        if a.setback:
            decl["kademe"] = True
        s = run(a.plan, a.out, proje=decl, denizlik_m=a.sill)
        _print(s)
        return 0 if s.get("model") else 2
    if a.cmd == "demo":
        from demo import main as demo_main
        return demo_main(["--sekil", a.shape, "--katlar", str(a.storeys), "--out", str(a.out)])
    if a.cmd == "bench":
        from dogrula.benchmark import main as bench_main
        sys.argv = ["archplan bench", "--n", str(a.n), "--seed", str(a.seed), "--out", str(a.out)]
        if a.strict:
            sys.argv.append("--strict")
        return bench_main()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
