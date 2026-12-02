"""End-to-end demo: synthetic draft plan DXF -> building model -> sections, elevations, roof plan (DXF) + IFC
+ independent audit.

    python demo.py [--sekil T|L|U|dikdortgen] [--katlar 2] [--out out/]      (or: archplan demo)

The draft DXF is produced by the synthetic generator (no real project data ships with this repository).
Everything after step 1 sees only the DXF file.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from dogrula.sentetik.dxf_yaz import dxf_yaz
from dogrula.sentetik.uretici import Parametre, uret
from pipeline import run

SHAPES = {
    "dikdortgen": Parametre(sekil="dikdortgen", govde=(14000, 9000), mahal_sayisi=1),
    "L": Parametre(sekil="L", govde=(14000, 8000), kanat=(6000, 5000), mahal_sayisi=1),
    "T": Parametre(sekil="T", govde=(18000, 8000), kanat=(10000, 4000), mahal_sayisi=1),
    "U": Parametre(sekil="U", govde=(16000, 10000), kanat=(4000, 5000), mahal_sayisi=1),
}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sekil", choices=sorted(SHAPES), default="T")
    ap.add_argument("--katlar", type=int, default=2)
    ap.add_argument("--out", type=Path, default=Path("out"))
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)

    # 1) draft plan DXF (synthetic stand-in for an architect's sketch)
    p = Parametre(**{**SHAPES[a.sekil].__dict__, "kat_sayisi": a.katlar})
    taslak = a.out / "00_draft_plan.dxf"
    dxf_yaz(uret(p), taslak)

    # 2-4) read -> model -> drawings -> audit. Architect decisions are DECLARED, never read from output.
    summary = run(taslak, a.out, proje={"kat_yuksekligi": 2.8, "subasman": 0.0, "cati_egimi": 33,
                                         "sacak_genisligi": 0.6, "kademe": False},
                  denizlik_m=0.9, ad=f"demo-{a.sekil}")
    print(json.dumps(summary, indent=1, ensure_ascii=False, default=str))
    print(f"files in {a.out}/: " + ", ".join(sorted(f.name for f in a.out.iterdir())))
    audits = list(summary.get("independent_audit", {}).values()) + [summary.get("dimension_audit", "")]
    return 0 if summary.get("model") and not any(a.startswith("FAIL") for a in audits) else 1   # a failed audit fails


if __name__ == "__main__":
    raise SystemExit(main())
