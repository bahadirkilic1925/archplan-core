"""The whole chain as one function: draft plan DXF -> model -> drawings -> independent audit -> report."""
from __future__ import annotations

import json
from pathlib import Path

from algi.a1.adaptor import cevir
from algi.okuma.dxf_okuyucu import oku
from bina.geometri.prizma import Hat
from bina.ifc_disa import dogrula as ifc_dogrula, ifc_yaz
from bina.sema import Nokta2
from dogrula.denetim import kesit_denetle
from turet.cati_plani import cati_plani_dxf
from turet.gorunus import bina_zarf, gorunus_dxf
from turet.kesit import kesit_dxf
from turet.stil import yukle

DEFAULT_DECLARATION = {"kat_yuksekligi": 2.8, "subasman": 0.0, "cati_egimi": 33, "sacak_genisligi": 0.6, "kademe": False}


def run(plan: Path, out: Path, proje: dict | None = None, denizlik_m: float | None = None, ad: str | None = None) -> dict:
    """Run the chain. `proje` holds the architect's DECLARATIONS (storey height, plinth, roof pitch, eaves, setback);
    nothing in it is read from the drawing. Returns the summary that is also written to out/summary.json."""
    out.mkdir(parents=True, exist_ok=True)
    proje = {**DEFAULT_DECLARATION, **(proje or {})}
    r = oku(plan, denizlik_m=denizlik_m)
    bina, sorular = cevir(r.sozluk, proje=proje, ad=ad or Path(plan).stem)
    sorular = r.sorular + sorular
    _write_questions(out, sorular)
    if bina is None:
        summary = {"model": False, "reader": r.rapor, "questions": len(sorular)}
        (out / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
        return summary
    bina = bina.model_copy(update={"sorular": sorular})   # reader questions travel with the model

    stil = yukle()
    x0, y0, x1, y1 = bina_zarf(bina)
    xm, ym = (x0 + x1) / 2, (y0 + y1) / 2
    hatlar = {"A": Hat(a=Nokta2(x=xm + 350, y=y0 - 2000), b=Nokta2(x=xm + 350, y=y1 + 2000)),   # vertical cut
              "B": Hat(a=Nokta2(x=x0 - 2000, y=ym + 350), b=Nokta2(x=x1 + 2000, y=ym + 350))}   # horizontal cut
    bands = [(k.kot, k.kot + k.yukseklik) for k in bina.katlar]
    audit = {}
    for harf, hat in hatlar.items():
        sec = out / f"10_section_{harf}-{harf}.dxf"
        kesit_dxf(bina, hat, harf, stil, sec)
        try:   # independent audit: raw draft plan vs generated section FILE, 1 mm (never the model)
            a = kesit_denetle(Path(plan), sec, ((hat.a.x, hat.a.y), (hat.b.x, hat.b.y)), bands, stil)
            audit[f"section_{harf}"] = {"ok": a.ok, "max_dev_mm": a.max_dev_mm, "bands": a.bands, "problems": a.problems}
        except ValueError as e:   # e.g. plan without $INSUNITS: the audit refuses to guess
            audit[f"section_{harf}"] = {"ok": None, "skipped": str(e)}
    for yon in ("on", "arka", "sag", "sol"):
        gorunus_dxf(bina, yon, stil, out / f"20_elevation_{yon}.dxf")
    cati_plani_dxf(bina, stil, out / "30_roof_plan.dxf", hatlar=hatlar)
    ifc = out / "40_model.ifc"
    ifc_yaz(bina, ifc)
    ifc_v = ifc_dogrula(ifc)

    (out / "AUDIT.json").write_text(json.dumps(audit, indent=1, ensure_ascii=False), encoding="utf-8")
    (out / "model.json").write_text(bina.model_dump_json(indent=1), encoding="utf-8")
    summary = {"model": True, "reader": r.rapor, "floors": len(bina.katlar), "questions": len(sorular),
               "roof_planes": len(bina.cati.yuzeyler) if bina.cati else 0, "ifc_errors": ifc_v.get("hata"),
               "independent_audit": {k: ("SKIPPED" if v.get("ok") is None else f"{'PASS' if v['ok'] else 'FAIL'} (max {v['max_dev_mm']} mm)")
                                     for k, v in audit.items()}}
    (out / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    return summary


def _write_questions(out: Path, sorular) -> None:
    lines = ["# Open questions", "", "Things the drawing does not state. Nothing below was guessed silently;",
             "provisional values are marked GEÇİCİ in the model.", ""]
    lines += [f"- **{s.ne}** ({s.nerede}): {s.ayrinti}" for s in sorular] or ["- none"]
    (out / "QUESTIONS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
