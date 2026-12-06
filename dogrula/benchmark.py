"""Randomised round-trip benchmark with perturbations.

    python -m dogrula.benchmark --n 300 --seed 7 --out docs/benchmark

For every case: a random synthetic building (known truth) is written to DXF, the DXF is perturbed
(independently of the reader), read back, turned into a model and compared element by element with the
truth. Every score line carries its denominator (cases attempted), the failure classes and the threshold.

Perturbations
  none        clean drawing (cm units)
  units_mm    same drawing in millimetre units
  no_layers   every entity moved to layer "0" (name-independent detection)
  renamed_layers  every role renamed to one alias drawn from LAYER_ALIASES (office-to-office naming variety)
  rot_0.5     whole drawing rotated 0.5 deg (typical hand-drafted skew)
  rot_30      whole drawing rotated 30 deg
  jitter_0.1  every polygon vertex displaced by N(0, 0.1 mm)
  jitter_0.5  every polygon vertex displaced by N(0, 0.5 mm)
  no_tags     door/window tags deleted (expected: openings NOT modelled, one question each — never invented)
  line_pairs  walls drawn as loose LINEs up to the column faces, the way office drafts draw them (issue R1).
              Wall segmentation is then a modelling choice, so this row compares the load-bearing BODY
              (walls + columns) at 1 mm instead of wall counts.
  clutter     structural grid, dimensions, column hatches, furniture blocks, area labels, notes: all to be IGNORED
  messy       per case one wall style (polygons / line pairs / cut at openings) + clutter + office layer names +
              0.5 deg rotation + 0.1 mm noise, composed in one file
  broken_walls  walls cut at every opening (issue R2): a window keeps its glazing rectangle in the gap, a door
              leaves an empty gap with a leaf LINE and a swing ARC, as office drafts draw them
"""
from __future__ import annotations

import argparse
import json
import math
import random
import re
import statistics
import tempfile
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Literal

import ezdxf
from ezdxf.math import Matrix44
from shapely.affinity import rotate as s_rotate
from shapely.affinity import translate as s_translate
from shapely.geometry import Point
from shapely.ops import unary_union

from algi.a1.adaptor import cevir
from algi.okuma.dxf_okuyucu import oku
from bina.geometri.cokgen import shapely_e
from dogrula.sentetik.dxf_yaz import dxf_yaz
from dogrula.sentetik.uretici import Parametre, uret

TOL_MM = 1.0
PERTURBATIONS = ["none", "units_mm", "no_layers", "renamed_layers", "rot_0.5", "rot_30", "jitter_0.1", "jitter_0.5", "no_tags",
                 "line_pairs", "broken_walls", "clutter", "messy"]
# One consistent alias per role and drawing, from naming styles seen across offices. The pool is OUR choice
# (illustrative), not a measured distribution.
LAYER_ALIASES = {"DUVAR": ["DUVAR", "WALL", "A-WALL", "Duv_dis", "TUĞLA", "BİMS", "perde", "0"],
                 "KOLON": ["KOLON", "S-COLS", "Kolonlar", "BETONARME", "0"],
                 "KAPI": ["KAPI", "A-DOOR", "Doğrama", "DOGRAMA", "0"],
                 "PENCERE": ["PENCERE", "A-GLAZ", "Doğrama", "DOGRAMA", "0"],
                 "CERCEVE": ["CERCEVE", "PAFTA", "Defpoints", "0"]}
_TAG = re.compile(r"^\s*[KPF]\s*\d*\s*[\s(]\s*\d", re.I)   # a door/window tag in either form (audits.md)


def random_parametre(rng: random.Random) -> Parametre:
    sekil: Literal["dikdortgen", "T", "L", "U"] = rng.choice(["dikdortgen", "L", "T", "U"])
    a = rng.randrange(9000, 24001, 100)
    b = rng.randrange(7000, 14001, 100)
    kanat = (0.0, 0.0)
    if sekil == "L":
        kanat = (rng.randrange(3000, int(a * 0.6), 100), rng.randrange(3000, 7001, 100))
    elif sekil == "T":
        kanat = (rng.randrange(4000, int(a * 0.7), 100), rng.randrange(3000, 7001, 100))
    elif sekil == "U":
        kanat = (rng.randrange(3000, int(a * 0.35), 100), rng.randrange(3000, 7001, 100))
    katlar = rng.randint(1, 4)
    kademe = rng.choice([0.0, 0.0, 0.0, 600.0, 1000.0]) if katlar > 1 and sekil == "dikdortgen" else 0.0
    return Parametre(sekil=sekil, govde=(float(a), float(b)), kanat=(float(kanat[0]), float(kanat[1])),
                     kat_sayisi=katlar, kat_yukseklik=float(rng.choice([2800, 3000, 3200])),
                     duvar_kalinlik=float(rng.choice([150, 200, 250, 300])), kolon=float(rng.choice([300, 350, 400, 500])),
                     kademe=kademe, mahal_sayisi=1)


STAIR_RISERS = (16, 17, 18)
STAIR_GOING_MM = (250.0, 270.0, 280.0, 300.0)
STAIR_WIDTH_MM = (1000.0, 1100.0, 1200.0)


def with_stair(p: Parametre, srng: random.Random) -> Parametre:
    """R1e: one straight flight on every storey but the top, where it fits in the first room (the generator's
    rule). Drawn from its OWN stream `srng`, three draws per case whether used or not, so every other part of every
    case is the same building as without stairs."""
    st = (srng.choice(STAIR_RISERS), srng.choice(STAIR_GOING_MM), srng.choice(STAIR_WIDTH_MM))
    if p.kat_sayisi < 2:
        return p
    q = replace(p, merdiven=st)
    try:
        uret(q)
    except ValueError:   # "merdiven ilk mahale sığmıyor": a wing corner outside the shape (L/T/U); no flight
        return p
    return q


def _steps(kind: str, rng: random.Random) -> list[str]:
    """A perturbation is one step or a composite. `messy` draws its wall drafting style per case (polygons, loose
    line pairs, or cut at openings), then adds clutter, office layer names, 0.5 deg rotation and 0.1 mm noise.
    Order matters: wall styles and clutter find elements by the generator's layer names, so renaming comes after."""
    if kind == "messy":
        style = rng.choice(["", "line_pairs", "broken_walls"])
        return [s for s in (style, "clutter", "renamed_layers", "jitter_0.1", "rot_0.5") if s]
    return kind.split("+")   # ad-hoc composites for diagnosis, e.g. line_pairs+rot_0.5


def _perturb(src: Path, dst: Path, kind: str, rng: random.Random) -> float:
    """Apply a perturbation to the DXF file. Returns the rotation in degrees (0 if none)."""
    doc = ezdxf.readfile(str(src))
    deg = 0.0
    for step in _steps(kind, rng):
        deg += _apply(doc, step, rng)
    doc.saveas(str(dst))
    return deg


def _apply(doc, kind: str, rng: random.Random) -> float:
    msp = doc.modelspace()
    deg = 0.0
    if kind == "clutter":
        from dogrula.sentetik.daginik import add_clutter
        unit_mm = 10.0 if doc.header.get("$INSUNITS", 0) == 5 else 1.0
        add_clutter(doc, rng, unit_mm)
    elif kind == "no_layers":
        for e in msp:
            e.dxf.layer = "0"
    elif kind == "renamed_layers":
        pick = {k: rng.choice(v) for k, v in LAYER_ALIASES.items()}
        for e in msp:
            e.dxf.layer = pick.get(e.dxf.layer, e.dxf.layer)
    elif kind.startswith("rot_"):
        deg = float(kind.split("_")[1])
        m = Matrix44.z_rotate(math.radians(deg))
        for e in msp:
            e.transform(m)
    elif kind.startswith("jitter_"):
        sigma_mm = float(kind.split("_")[1])
        unit_mm = 10.0  # benchmark writes cm drawings for every perturbation except units_mm
        for e in msp.query("LWPOLYLINE"):
            pts = [(x + rng.gauss(0, sigma_mm) / unit_mm, y + rng.gauss(0, sigma_mm) / unit_mm) for x, y in e.get_points("xy")]
            e.set_points(pts, format="xy")
    elif kind == "line_pairs":
        from shapely.geometry import Polygon as _P
        cols = unary_union([_P([(x, y) for x, y in e.get_points("xy")]) for e in msp.query("LWPOLYLINE")
                            if e.dxf.layer == "KOLON"])
        for e in list(msp.query("LWPOLYLINE")):
            if e.dxf.layer != "DUVAR":
                continue
            body = _P([(x, y) for x, y in e.get_points("xy")]).difference(cols)
            for g in getattr(body, "geoms", [body]):
                c = list(g.exterior.coords)
                for a, b in zip(c[:-1], c[1:]):
                    msp.add_line(a, b, dxfattribs={"layer": "DUVAR"})
            msp.delete_entity(e)
    elif kind == "broken_walls":
        from shapely.geometry import Polygon as _P
        walls = [e for e in msp.query("LWPOLYLINE") if e.dxf.layer == "DUVAR"]
        opens = [(e, _P([(x, y) for x, y in e.get_points("xy")])) for e in msp.query("LWPOLYLINE")
                 if e.dxf.layer in ("KAPI", "PENCERE")]
        for w in walls:
            wg = _P([(x, y) for x, y in w.get_points("xy")])
            inside = [g for _, g in opens if wg.buffer(1e-6).contains(g)]
            if not inside:
                continue
            rest = wg.difference(unary_union(inside))
            for g in getattr(rest, "geoms", [rest]):
                msp.add_lwpolyline(list(g.exterior.coords)[:-1], close=True, dxfattribs={"layer": "DUVAR"})
            msp.delete_entity(w)
        for e, g in opens:
            if e.dxf.layer != "KAPI":
                continue
            r = g.minimum_rotated_rectangle; c = list(r.exterior.coords)[:4]
            e1 = (c[1][0] - c[0][0], c[1][1] - c[0][1]); e2 = (c[2][0] - c[1][0], c[2][1] - c[1][1])
            L1, L2 = math.hypot(*e1), math.hypot(*e2)
            along, depth, p0 = (e1, e2, c[0]) if L1 >= L2 else (e2, e1, c[1])
            w_ = max(L1, L2); nd = math.hypot(*depth)
            ux, uy = along[0] / w_, along[1] / w_; nx, ny = depth[0] / nd, depth[1] / nd
            leaf_end = (p0[0] + nx * (nd + w_), p0[1] + ny * (nd + w_))
            msp.add_line(p0, leaf_end, dxfattribs={"layer": "KAPI"})                       # door leaf, open 90 deg
            a0 = math.degrees(math.atan2(ny, nx)); a1 = math.degrees(math.atan2(uy, ux))
            msp.add_arc(p0, w_, min(a0, a1), max(a0, a1), dxfattribs={"layer": "KAPI"})     # swing
            msp.delete_entity(e)
    elif kind == "no_tags":
        for e in list(msp.query("TEXT")):
            if _TAG.match(e.dxf.text or ""):
                msp.delete_entity(e)
    return deg


@dataclass
class Result:
    ok: bool
    failure: str = ""
    max_err_mm: float = 0.0
    questions: int = 0
    seconds: float = 0.0
    detail: dict = field(default_factory=dict)


def shape_err(a, b) -> float:
    """max(discrete Hausdorff, width of the thickest part of the symmetric difference).
    Discrete Hausdorff looks at vertices only: a wall the reader invents between two existing corners (closing a T
    junction) has all its vertices on the truth's and scored 0.0 mm while adding 0.86 m2 (measured, line_pairs dev
    case found by the audit bench). The width is twice the radius of the largest inscribed circle. Pieces thinner
    than TOL_MM (they vanish under an erosion by TOL_MM / 2) cannot decide pass/fail and are skipped: noisy rows
    leave thousands of such slivers along every face."""
    import shapely
    err = a.hausdorff_distance(b)
    sd = a.symmetric_difference(b)
    for g in getattr(sd, "geoms", [sd]):
        if g.geom_type == "Polygon" and g.area > 0 and not g.buffer(-TOL_MM / 2.0).is_empty:
            err = max(err, 2.0 * shapely.maximum_inscribed_circle(g, 0.05).length)
    return err


def _walls(kat):
    return unary_union([shapely_e(d.prizma.taban) for d in kat.duvarlar])


def _body(kat):
    return unary_union([shapely_e(d.prizma.taban) for d in kat.duvarlar] + [shapely_e(c.prizma.taban) for c in kat.kolonlar])


def run_case(p: Parametre, kind: str, rng: random.Random, tmp: Path, reader: str = "geometri") -> Result:
    t0 = time.perf_counter()
    truth = uret(p)
    # unique names per case: reusing one file name hit a Windows file lock (instrument defect, jitter case 290)
    stem = f"{kind}-{rng.getrandbits(32):08x}"
    raw, f = tmp / f"{stem}-raw.dxf", tmp / f"{stem}.dxf"
    dxf_yaz(truth, raw, birim_metre=1000.0 if kind == "units_mm" else 100.0)
    deg = _perturb(raw, f, kind, rng)
    try:
        r = oku(f, denizlik_m=p.pencere[2] / 1000.0, siniflama=reader)
        got, sorular = cevir(r.sozluk, proje={"kat_yuksekligi": p.kat_yukseklik / 1000.0, "subasman": 0.0}, ad="bench")
    except Exception as e:  # a crash is a failure class, not a skipped case
        return Result(False, f"crash:{type(e).__name__}", seconds=time.perf_counter() - t0)
    nq = len(r.sorular) + len(sorular)
    if got is None:
        return Result(False, "no_model", questions=nq, seconds=time.perf_counter() - t0)
    if len(got.katlar) != len(truth.katlar):
        return Result(False, "floor_count", questions=nq, seconds=time.perf_counter() - t0)

    # truth in the reader's frame: rotate like the drawing, then move floor-0 wall-bbox min to the origin
    def rot(g):
        return s_rotate(g, deg, origin=(0, 0)) if deg else g
    body_mode = kind == "messy" or "line_pairs" in kind.split("+")   # wall segmentation is a modelling choice there: compare the body
    x0, y0, _, _ = rot(_walls(truth.kat(0))).bounds
    if body_mode:
        # the model's origin is ITS walls' bbox; with walls stopping at column faces, a rotated drawing's wall bbox
        # is smaller than the truth's (corners are columns). Compare like with like: floor-0 BODY bbox on both sides.
        # One translation for all storeys, so storey alignment is still checked. (Instrument defect, line_pairs+rot_0.5.)
        bx, by, _, _ = rot(_body(truth.kat(0))).bounds
        gx, gy, _, _ = _body(got.katlar[0]).bounds
        x0, y0 = bx - gx, by - gy

    def compare(T):
        """-> (failure Result or None, max error mm, matched centroid pairs)"""
        err, pairs = 0.0, []
        for kt, kg in zip(truth.katlar, got.katlar):
            if (not body_mode and len(kg.duvarlar) != len(kt.duvarlar)) or len(kg.kolonlar) != len(kt.kolonlar):
                return Result(False, "element_count", questions=nq, seconds=time.perf_counter() - t0), 0.0, []
            a, b = (T(_body(kt)), _body(kg)) if body_mode else (T(_walls(kt)), _walls(kg))
            err = max(err, shape_err(a, b))
            # (no centroid pair for the wall union: overlaps at junctions move its centroid by up to 10 mm while its
            #  boundary is within 0.8 mm — not a position estimate)
            for e in kt.kolonlar:
                gt = T(shapely_e(e.prizma.taban))
                best = shapely_e(min(kg.kolonlar, key=lambda g: shapely_e(g.prizma.taban).centroid.distance(gt.centroid)).prizma.taban)
                err = max(err, gt.hausdorff_distance(best))
                pairs.append((gt.centroid, best.centroid))
            # stairs (R1e): the same number of flights per storey (an invented flight fails), each matched to
            # the nearest; the same riser count; every riser line's ends at 1 mm, in order (the direction is
            # tested: riser 1 is the bottom step); the riser height.
            if len(kg.merdivenler) != len(kt.merdivenler):
                return Result(False, "stair_count", questions=nq, seconds=time.perf_counter() - t0), 0.0, []
            for m in kt.merdivenler:
                c = T(shapely_e(m.prizma.taban)).centroid
                mg = min(kg.merdivenler, key=lambda g: shapely_e(g.prizma.taban).centroid.distance(c))
                rt, rg = m.rihtlar or [], mg.rihtlar or []
                if len(rg) != len(rt):
                    return Result(False, "riser_count", questions=nq, seconds=time.perf_counter() - t0), 0.0, []
                for a, b in zip(rt, rg):
                    ta, tb = T(Point(a.a.x, a.a.y)), T(Point(a.b.x, a.b.y))
                    ga, gb = Point(b.a.x, b.a.y), Point(b.b.x, b.b.y)
                    err = max(err, min(max(ta.distance(ga), tb.distance(gb)), max(ta.distance(gb), tb.distance(ga))))
                err = max(err, abs((mg.riht_yukseklik or 0.0) - (m.riht_yukseklik or 0.0)))
            if kind == "no_tags":
                if kg.bosluklar:   # an opening without a tag must NOT be modelled (height unknown)
                    return Result(False, "invented_opening", questions=nq, seconds=time.perf_counter() - t0), 0.0, []
                continue
            if sorted(b_.tur for b_ in kg.bosluklar) != sorted(b_.tur for b_ in kt.bosluklar):
                return Result(False, "opening_type", questions=nq, seconds=time.perf_counter() - t0), 0.0, []
            for e in kt.bosluklar:
                gt = T(shapely_e(e.prizma.taban))
                bo = min(kg.bosluklar, key=lambda g: shapely_e(g.prizma.taban).centroid.distance(gt.centroid))
                best = shapely_e(bo.prizma.taban)
                err = max(err, gt.hausdorff_distance(best),
                          abs(bo.prizma.z0 - e.prizma.z0), abs(bo.prizma.yukseklik - e.prizma.yukseklik))
                pairs.append((gt.centroid, best.centroid))
        return None, err, pairs

    def T0(g):
        return s_translate(rot(g), -x0, -y0)

    # 1) convention-anchored: the model's origin (floor-0 wall bbox min) against the truth's. Its estimate carries
    #    noise of its own (median 0.22 mm at jitter_0.5) that is added to EVERY vertex although no element is wrong.
    fail, err_origin, pairs = compare(T0)
    if fail is not None:
        return fail
    # 2) reported: the same comparison after ONE translation for the whole building (all storeys), the mean
    #    centroid offset of the matched columns and openings. The origin is a convention, not geometry; storey alignment is still
    #    tested because all storeys share the translation. Threshold unchanged (1 mm). Changed after observing
    #    jitter_0.5 (see docs/benchmark/README.md); the convention-anchored count stays in every row.
    dx = sum(b.x - a.x for a, b in pairs) / len(pairs)
    dy = sum(b.y - a.y for a, b in pairs) / len(pairs)
    _, err, _ = compare(lambda g: s_translate(T0(g), dx, dy))
    if kind == "no_tags":
        n_open = sum(len(k.bosluklar) for k in truth.katlar)
        n_q = sum(1 for s_ in sorular if s_.ne == "yükseklik")
        if n_q != n_open:
            return Result(False, "missing_question", err, nq, time.perf_counter() - t0)
    ok = err <= TOL_MM
    return Result(ok, "" if ok else "over_1mm", round(err, 4), nq, time.perf_counter() - t0,
                  detail={"err_origin_mm": round(err_origin, 4), "ok_origin": err_origin <= TOL_MM})


def write_outputs(out: Path, meta: dict, rows: list, raw: dict) -> None:
    """results.json + table.md. Rows are independent (rng seeded per row), so runs of single rows (`--only`)
    merged with `--merge` give the same files as one full run."""
    (out / "results.json").write_text(json.dumps({"meta": meta, "rows": rows, "cases": raw}, indent=1), encoding="utf-8")
    lines = ["| perturbation | passed / cases | failure classes | median err (mm) | max err (mm) | median questions | s/case "
             "| origin-anchored ¹ |",
             "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        fc = ", ".join(f"{k} {v}" for k, v in sorted(r["failures"].items())) or "—"
        lines.append(f"| `{r['perturbation']}` | **{r['passed']} / {r['cases']}** | {fc} | {r['median_err_mm']} | "
                     f"{r['max_err_mm']} | {r['median_questions']} | {r['seconds_per_case']} | {r['passed_origin_anchored']} |")
    lines += ["", "¹ passed when the model's origin convention (floor-0 wall bbox min) is compared with the truth's instead "
              "of aligning the building by one translation; see docs/benchmark/README.md."]
    (out / "table.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


def main() -> int:
    ap = argparse.ArgumentParser(description="randomised round-trip benchmark")
    ap.add_argument("--n", type=int, default=300, help="cases per perturbation")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", type=Path, default=Path("docs/benchmark"))
    ap.add_argument("--strict", action="store_true",
                    help="exit 1 if any case CRASHED (wrong answers are results, crashes are defects); CI runs it "
                         "with -W error::RuntimeWarning so a numeric warning surfaces as a crash")
    ap.add_argument("--only", nargs="*", default=None)
    ap.add_argument("--merge", nargs="+", type=Path, default=None,
                    help="merge the results.json of earlier single-row runs into --out (no cases are run)")
    ap.add_argument("--reader", choices=["geometri", "katman"], default="geometri",
                    help="katman = name-based BASELINE (ablation only)")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    if a.merge:
        parts = [json.loads((d / "results.json").read_text(encoding="utf-8")) for d in a.merge]
        metas = [{k: v for k, v in p["meta"].items()} for p in parts]
        if any(m != metas[0] for m in metas):
            raise SystemExit("merge: runs differ in seed, n, threshold or reader")
        order = {k: i for i, k in enumerate(PERTURBATIONS)}
        rows = sorted((r for p in parts for r in p["rows"]), key=lambda r: order.get(r["perturbation"], 99))
        if len({r["perturbation"] for r in rows}) != len(rows):
            raise SystemExit("merge: a row appears twice")
        write_outputs(a.out, metas[0], rows, {k: v for p in parts for k, v in p["cases"].items()})
        return 0
    rows, raw = [], {}
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        for kind in (a.only or PERTURBATIONS):
            rng = random.Random(f"{a.seed}-{kind}")
            srng = random.Random(f"{a.seed}-{kind}-stairs")
            res = [run_case(with_stair(random_parametre(rng), srng), kind, rng, tmp, a.reader) for _ in range(a.n)]
            fails: dict[str, int] = {}
            for r in res:
                if not r.ok:
                    fails[r.failure] = fails.get(r.failure, 0) + 1
            errs = [r.max_err_mm for r in res if r.failure in ("", "over_1mm")]
            rows.append({"perturbation": kind, "passed": sum(r.ok for r in res), "cases": len(res),
                         "passed_origin_anchored": sum(bool(r.detail.get("ok_origin")) for r in res),
                         "failures": fails, "median_err_mm": round(statistics.median(errs), 4) if errs else None,
                         "max_err_mm": round(max(errs), 4) if errs else None,
                         "median_questions": statistics.median(r.questions for r in res),
                         "seconds_per_case": round(statistics.mean(r.seconds for r in res), 3)})
            raw[kind] = [r.__dict__ for r in res]
            print(f"{kind:12s} {rows[-1]['passed']}/{rows[-1]['cases']}  fails={fails}  max={rows[-1]['max_err_mm']} mm")
    meta = {"seed": a.seed, "n_per_perturbation": a.n, "threshold_mm": TOL_MM, "reader": a.reader,
            "threshold_source": "fixed before the run: 1 mm (architectural dimensions have no tolerance)",
            "label": "ACCURACY vs independently generated synthetic truth (not fidelity to own output)",
            "denominator": "cases attempted per perturbation; crashes and missing models count as failures"}
    write_outputs(a.out, meta, rows, raw)
    crashes = sum(n for r in rows for f, n in r["failures"].items() if f.startswith("crash"))
    if a.strict and crashes:
        print(f"STRICT: {crashes} crashed case(s)")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
