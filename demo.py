"""End-to-end demo: draft floor-plan DXF -> building model -> sections, elevations, roof plan (DXF) + IFC.

    python demo.py [--sekil T|L|U|dikdortgen] [--katlar 2] [--out out/]

The draft DXF is produced by the synthetic generator (no real project data ships with this repository).
Everything after step 1 sees only the DXF file.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from algi.a1.adaptor import cevir
from algi.okuma.dxf_okuyucu import oku
from bina.geometri.prizma import Hat
from bina.ifc_disa import ifc_yaz, dogrula as ifc_dogrula
from bina.sema import Nokta2
from dogrula.denetim import kesit_denetle
from dogrula.sentetik.dxf_yaz import dxf_yaz
from dogrula.sentetik.uretici import Parametre, uret
from turet.cati_plani import cati_plani_dxf
from turet.gorunus import bina_zarf, gorunus_dxf
from turet.kesit import kesit_dxf
from turet.stil import yukle

SHAPES = {
    "dikdortgen": Parametre(sekil="dikdortgen", govde=(14000, 9000), mahal_sayisi=1),
    "L": Parametre(sekil="L", govde=(14000, 8000), kanat=(6000, 5000), mahal_sayisi=1),
    "T": Parametre(sekil="T", govde=(18000, 8000), kanat=(10000, 4000), mahal_sayisi=1),
    "U": Parametre(sekil="U", govde=(16000, 10000), kanat=(4000, 5000), mahal_sayisi=1),
}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sekil", choices=sorted(SHAPES), default="T")
    ap.add_argument("--katlar", type=int, default=2)
    ap.add_argument("--out", type=Path, default=Path("out"))
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)

    # 1) draft plan DXF (synthetic stand-in for an architect's sketch)
    p = SHAPES[a.sekil]
    p = Parametre(**{**p.__dict__, "kat_sayisi": a.katlar})
    taslak = a.out / "00_draft_plan.dxf"
    dxf_yaz(uret(p), taslak)

    # 2) read the DXF (geometry-first) and build the model. Architect decisions are DECLARED, never read from output.
    r = oku(taslak, denizlik_m=0.9)
    proje = {"kat_yuksekligi": 2.8, "subasman": 0.0, "cati_egimi": 33, "sacak_genisligi": 0.6, "kademe": False}
    bina, sorular = cevir(r.sozluk, proje=proje, ad=f"demo-{a.sekil}")
    sorular = r.sorular + sorular
    if bina is None:
        print("model could not be built:", *[f"- {s.ne}: {s.ayrinti}" for s in sorular], sep="\n")
        return 1

    # 3) drawings from the model only
    stil = yukle()
    x0, y0, x1, y1 = bina_zarf(bina)
    xm, ym = (x0 + x1) / 2, (y0 + y1) / 2
    hatlar = {"A": Hat(a=Nokta2(x=xm + 350, y=y0 - 2000), b=Nokta2(x=xm + 350, y=y1 + 2000)),   # vertical cut
              "B": Hat(a=Nokta2(x=x0 - 2000, y=ym + 350), b=Nokta2(x=x1 + 2000, y=ym + 350))}   # horizontal cut
    out = {}
    bands = [(k.kot, k.kot + k.yukseklik) for k in bina.katlar]
    audit = {}
    for harf, hat in hatlar.items():
        sec = a.out / f"10_section_{harf}-{harf}.dxf"
        out[f"section_{harf}"] = kesit_dxf(bina, hat, harf, stil, sec)
        # independent audit: raw draft plan vs generated section file, 1 mm (never the model)
        r_a = kesit_denetle(taslak, sec, ((hat.a.x, hat.a.y), (hat.b.x, hat.b.y)), bands, stil)
        audit[f"section_{harf}"] = {"ok": r_a.ok, "max_dev_mm": r_a.max_dev_mm, "bands": r_a.bands, "problems": r_a.problems}
    (a.out / "AUDIT.json").write_text(json.dumps(audit, indent=1, ensure_ascii=False), encoding="utf-8")
    for yon in ("on", "arka", "sag", "sol"):
        out[f"elevation_{yon}"] = gorunus_dxf(bina, yon, stil, a.out / f"20_elevation_{yon}.dxf")
    out["roof_plan"] = cati_plani_dxf(bina, stil, a.out / "30_roof_plan.dxf", hatlar=hatlar)
    ifc = a.out / "40_model.ifc"
    out["ifc"] = ifc_yaz(bina, ifc)
    out["ifc_validation"] = ifc_dogrula(ifc)

    # 4) open questions instead of silent guesses
    (a.out / "QUESTIONS.md").write_text(
        "# Open questions\n\n" + "\n".join(f"- **{s.ne}** ({s.nerede}): {s.ayrinti}" for s in sorular) + "\n",
        encoding="utf-8")
    (a.out / "model.json").write_text(bina.model_dump_json(indent=1), encoding="utf-8")
    summary = {"reader": r.rapor, "floors": len(bina.katlar), "questions": len(sorular),
               "roof_planes": len(bina.cati.yuzeyler) if bina.cati else 0,
               "ifc_errors": out["ifc_validation"].get("hata"),
               "independent_audit": {k: f"{'PASS' if v['ok'] else 'FAIL'} (max {v['max_dev_mm']} mm)" for k, v in audit.items()}}
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    print(json.dumps(summary, indent=1, ensure_ascii=False, default=str))
    print(f"files in {a.out}/: " + ", ".join(sorted(f.name for f in a.out.iterdir())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
