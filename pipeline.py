"""The whole chain as one function: draft plan DXF -> model -> drawings -> independent audit -> report."""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from shapely.geometry import LineString

from algi.a1.adaptor import cevir
from algi.okuma.dxf_okuyucu import oku
from bina.geometri.cokgen import shapely_e
from bina.geometri.prizma import Hat
from bina.ifc_disa import dogrula as ifc_dogrula
from bina.ifc_disa import ifc_yaz
from bina.sema import Nokta2
from dogrula.denetim import cati_denetle, gorunus_denetle, kesit_denetle
from dogrula.olcu_denetim import olcu_denetle
from turet import liste
from turet.cati_plani import cati_plani_dxf
from turet.gorunus import gorunus_dxf, gorunus_hat
from turet.kesit import kesit_dxf
from turet.stil import katman, yukle

DEFAULT_DECLARATION: dict[str, Any] = {"kat_yuksekligi": 2.8, "subasman": 0.0, "cati_egimi": 33, "sacak_genisligi": 0.6, "kademe": False}


def _building_axis(bina) -> float:
    """Dominant wall direction (radians, mod 90 deg), length^2-weighted circular mean over all storeys."""
    c = s_ = 0.0
    for k in bina.katlar:
        for w in k.duvarlar:
            p = [(q.x, q.y) for q in w.prizma.taban.dis]
            e = max(((p[i][0] - p[i - 1][0], p[i][1] - p[i - 1][1]) for i in range(len(p))), key=lambda v: math.hypot(*v))
            a, L = math.atan2(e[1], e[0]), math.hypot(*e)
            c += math.cos(4 * a) * L * L
            s_ += math.sin(4 * a) * L * L
    return math.atan2(s_, c) / 4.0 if (c or s_) else 0.0


def _section_lines(bina) -> dict:
    """A-A perpendicular to the building's dominant axis, B-B along it,
    both through the centre offset by 350 mm. Drawn in the building's own axes, as an architect draws them: a line
    in the sheet's x/y axes would cross the walls of a rotated drawing at a grazing angle.
    Stairs (G1): when neither line runs along the lowest straight flight, a third line C-C runs along that flight's
    centre line in the same axes, so the steps are shown as architects draw them. A-A and B-B never move."""
    t = _building_axis(bina)
    ux, uy = math.cos(t), math.sin(t)          # building axis
    vx, vy = -uy, ux                           # perpendicular
    pts = [(q.x, q.y) for k in bina.katlar for w in k.duvarlar for q in w.prizma.taban.dis]
    us = [x * ux + y * uy for x, y in pts]
    vs = [x * vx + y * vy for x, y in pts]
    um, vm = (min(us) + max(us)) / 2, (min(vs) + max(vs)) / 2
    w = lambda u, v: Nokta2(x=u * ux + v * vx, y=u * uy + v * vy)
    hatlar = {"A": Hat(a=w(um + 350, min(vs) - 2000), b=w(um + 350, max(vs) + 2000)),
              "B": Hat(a=w(min(us) - 2000, vm + 350), b=w(max(us) + 2000, vm + 350))}
    kollar = [md for k in sorted(bina.katlar, key=lambda k: k.kot) for md in k.merdivenler if md.rihtlar and len(md.rihtlar) >= 2]
    if kollar:
        md = kollar[0]
        rs = md.rihtlar or []
        mx = sum((r.a.x + r.b.x) / 2 for r in rs) / len(rs)
        my = sum((r.a.y + r.b.y) / 2 for r in rs) / len(rs)
        dx, dy = rs[-1].a.x - rs[0].a.x, rs[-1].a.y - rs[0].a.y
        L = math.hypot(dx, dy)
        kova = shapely_e(md.prizma.taban)

        def boyuna(h: Hat) -> bool:      # the line runs along the flight and through its well
            tx, ty = h.b.x - h.a.x, h.b.y - h.a.y
            return abs(tx * dy - ty * dx) <= 0.02 * math.hypot(tx, ty) * L and                 LineString([(h.a.x, h.a.y), (h.b.x, h.b.y)]).intersects(kova)
        if not any(boyuna(h) for h in hatlar.values()):
            if abs(dx * ux + dy * uy) >= abs(dx * vx + dy * vy):
                v = mx * vx + my * vy
                hatlar["C"] = Hat(a=w(min(us) - 2000, v), b=w(max(us) + 2000, v))
            else:
                u = mx * ux + my * uy
                hatlar["C"] = Hat(a=w(u, min(vs) - 2000), b=w(u, max(vs) + 2000))
    return hatlar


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
    hatlar = _section_lines(bina)
    bands = [(k.kot, k.kot + k.yukseklik) for k in bina.katlar]
    audit: dict[str, dict[str, Any]] = {}
    for harf, hat in hatlar.items():
        sec = out / f"10_section_{harf}-{harf}.dxf"
        kesit_dxf(bina, hat, harf, stil, sec)
        try:   # independent audit: raw draft plan vs generated section FILE, 1 mm (never the model)
            a = kesit_denetle(Path(plan), sec, ((hat.a.x, hat.a.y), (hat.b.x, hat.b.y)), bands, stil)
            audit[f"section_{harf}"] = {"ok": a.ok, "max_dev_mm": a.max_dev_mm, "bands": a.bands, "problems": a.problems}
        except ValueError as e:   # e.g. plan without $INSUNITS: the audit refuses to guess
            audit[f"section_{harf}"] = {"ok": None, "skipped": str(e)}
    dims: dict[str, dict[str, Any]] = {}
    for yon in ("on", "arka", "sag", "sol"):
        ev = out / f"20_elevation_{yon}.dxf"
        gorunus_dxf(bina, yon, stil, ev)
        h = gorunus_hat(bina, yon)
        try:   # V1: openings on the facade FILE vs the raw plan, 1 mm (never the model)
            a = gorunus_denetle(Path(plan), ev, ((h.a.x, h.a.y), (h.b.x, h.b.y)), bands, stil)
            audit[f"elevation_{yon}"] = {"ok": a.ok, "max_dev_mm": a.max_dev_mm, "bands": a.bands, "problems": a.problems}
        except ValueError as e:
            audit[f"elevation_{yon}"] = {"ok": None, "skipped": str(e)}
    # G2 dimension audit: every DIMENSION re-measured from the geometry drawn in the same file (never the model)
    for f in sorted(out.glob("10_section_*.dxf")) + sorted(out.glob("20_elevation_*.dxf")):
        g = "kesit" if f.name.startswith("10_") else "gorunus"
        body = {katman(stil, g, k)[0] for k in (("kesilen_duvar", "kesilen_kolon") if g == "kesit" else ("kutle",))}
        d = olcu_denetle(f, katman(stil, g, "olcu")[0], body)
        dims[f.stem] = {"ok": d.ok, "n": d.n, "max_dev_mm": d.max_dev_mm, "problems": d.problems}
    audit["dimensions"] = dims
    cati_plani_dxf(bina, stil, out / "30_roof_plan.dxf", hatlar=hatlar)
    if bina.cati and bina.cati.yuzeyler:
        try:   # V2: eaves outline in the roof-plan FILE vs raw top-storey outline + DECLARED eaves, 1 mm
            a = cati_denetle(Path(plan), out / "30_roof_plan.dxf", float(proje["sacak_genisligi"]) * 1000.0, stil)
            audit["roof_plan"] = {"ok": a.ok, "max_dev_mm": a.max_dev_mm, "bands": a.bands, "problems": a.problems}
        except ValueError as e:
            audit["roof_plan"] = {"ok": None, "skipped": str(e)}
    schedules = liste.write_csv(bina, out)
    liste.write_dxf(bina, out / "50_schedules.dxf")
    ifc = out / "40_model.ifc"
    ifc_yaz(bina, ifc)
    ifc_v = ifc_dogrula(ifc)

    (out / "AUDIT.json").write_text(json.dumps(audit, indent=1, ensure_ascii=False), encoding="utf-8")
    (out / "model.json").write_text(bina.model_dump_json(indent=1), encoding="utf-8")
    summary = {"model": True, "reader": r.rapor, "floors": len(bina.katlar), "questions": len(sorular),
               "roof_planes": len(bina.cati.yuzeyler) if bina.cati else 0, "ifc_errors": ifc_v.get("hata"),
               "schedules": schedules,
               "independent_audit": {k: ("SKIPPED" if v.get("ok") is None else f"{'PASS' if v['ok'] else 'FAIL'} (max {v['max_dev_mm']} mm)")
                                     for k, v in audit.items() if k != "dimensions"},
               "dimension_audit": (f"{'PASS' if all(v['ok'] for v in dims.values()) else 'FAIL'} "
                                   f"({sum(v['n'] for v in dims.values())} dimensions in {len(dims)} drawings, "
                                   f"max {max((v['max_dev_mm'] for v in dims.values()), default=0.0)} mm)")}
    (out / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    return summary


def _write_questions(out: Path, sorular) -> None:
    lines = ["# Open questions", "", "Things the drawing does not state. Nothing below was guessed silently;",
             "provisional values are marked GEÇİCİ in the model.", ""]
    lines += [f"- **{s.ne}** ({s.nerede}): {s.ayrinti}" for s in sorular] or ["- none"]
    (out / "QUESTIONS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
