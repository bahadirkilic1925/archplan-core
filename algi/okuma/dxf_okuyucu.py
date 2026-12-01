"""Standalone, geometry-first DXF floor-plan reader.

DXF -> reader dictionary (the input format of `algi.a1.adaptor.cevir`) + open questions.

Principles (see README):
  * Layer names are NOT used to classify entities. Classification is geometric:
      - frame (pafta)  : closed polygon that contains the centroids of >= 3 other polygons
      - wall           : elongated polygon (aspect >= WALL_MIN_ASPECT) not contained in another wall
      - opening        : elongated polygon lying inside a wall (door / window cut drawn over the wall)
      - column         : compact polygon (aspect < COLUMN_MAX_ASPECT) of column size
  * Drawing unit is inferred from wall thickness and cross-checked with $INSUNITS;
    disagreement becomes a question, never a silent pick.
  * Text is only a *prior*: it names rooms, gives floor numbers from sheet titles and the
    door/window type + size from tags such as "K1 90/210" (cm). It never removes geometry.
  * Anything the drawing does not state (window sill height, storey alignment) is returned
    as a question (`Soru`) — the model is never filled with an invented value.

Scope (v0): closed LWPOLYLINE / POLYLINE geometry and TEXT/MTEXT. Line-pair walls, blocks
and hatches are on the roadmap.
"""
from __future__ import annotations

import math
import re
import statistics
from dataclasses import dataclass, field
from pathlib import Path

import ezdxf
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

from bina.sema import Soru

WALL_MIN_ASPECT = 2.5
COLUMN_MAX_ASPECT = 2.0
COLUMN_MAX_SIDE_MM = 1200.0
WALL_THICKNESS_MM = (80.0, 600.0)        # plausible wall thickness band used for unit inference
OPENING_INSIDE_RATIO = 0.95              # share of an opening's area that must lie inside walls
TAG_MAX_DIST_MM = 2000.0                 # door/window tag search radius
_EPS = 1e-6                              # drawing units. An opening as deep as its wall shares both long edges with it;
                                         # on a rotated drawing GEOS can return a ZERO intersection for such near-coincident
                                         # rectangles (measured: benchmark rot_30, case 213). Growing the host by a negligible
                                         # epsilon makes the overlap test robust without changing any geometry.
_UNITS_MM = {4: 1.0, 5: 10.0, 6: 1000.0}  # $INSUNITS: mm, cm, m
_TAG = re.compile(r"^\s*([KP])\s*\d*\s+(\d+(?:[.,]\d+)?)\s*/\s*(\d+(?:[.,]\d+)?)\s*$", re.I)
_AREA = re.compile(r"^\s*\d+(?:[.,]\d+)?\s*m(²|2)\s*$", re.I)
_TITLE = re.compile(r"PLAN", re.I)


@dataclass
class _Poly:
    pts: list[tuple[float, float]]
    geom: Polygon
    kind: str = ""
    sides: tuple[float, float] = (0.0, 0.0)   # (short, long) of the minimum rotated rectangle
    angle: float = 0.0                         # direction of the long side, degrees [0, 180)


@dataclass
class _Text:
    text: str
    x: float
    y: float


@dataclass
class ReadResult:
    sozluk: dict
    sorular: list[Soru] = field(default_factory=list)
    rapor: dict = field(default_factory=dict)


def _rect_metrics(g: Polygon) -> tuple[tuple[float, float], float]:
    r = g.minimum_rotated_rectangle
    c = list(r.exterior.coords)[:4]
    e1 = (c[1][0] - c[0][0], c[1][1] - c[0][1])
    e2 = (c[2][0] - c[1][0], c[2][1] - c[1][1])
    l1, l2 = math.hypot(*e1), math.hypot(*e2)
    long_e = e1 if l1 >= l2 else e2
    ang = math.degrees(math.atan2(long_e[1], long_e[0])) % 180.0
    return (min(l1, l2), max(l1, l2)), ang


def _collect(doc) -> tuple[list[_Poly], list[_Text]]:
    polys, texts = [], []
    for e in doc.modelspace():
        t = e.dxftype()
        if t == "LWPOLYLINE" and e.closed:
            pts = [(float(p[0]), float(p[1])) for p in e.get_points("xy")]
        elif t == "POLYLINE" and e.is_closed:
            pts = [(float(v.dxf.location.x), float(v.dxf.location.y)) for v in e.vertices]
        elif t == "TEXT":
            p = e.dxf.insert
            texts.append(_Text(e.dxf.text, float(p.x), float(p.y)))
            continue
        elif t == "MTEXT":
            p = e.dxf.insert
            texts.append(_Text(e.plain_text(), float(p.x), float(p.y)))
            continue
        else:
            continue
        if len(pts) >= 3:
            g = Polygon(pts)
            if g.is_valid and g.area > 0:
                sides, ang = _rect_metrics(g)
                polys.append(_Poly(pts, g, sides=sides, angle=ang))
    return polys, texts


def _infer_unit(elongated: list[_Poly], insunits: int, sorular: list[Soru]) -> float | None:
    """mm per drawing unit, from the median short side of elongated polygons (walls and openings)."""
    if not elongated:
        sorular.append(Soru(nerede="çizim", ne="birim", ayrinti="duvar adayı yok; birim çıkarılamadı"))
        return None
    med = statistics.median(p.sides[0] for p in elongated)
    lo, hi = WALL_THICKNESS_MM
    fits = [mm for mm in (1.0, 10.0, 1000.0) if lo <= med * mm <= hi]
    header = _UNITS_MM.get(insunits)
    if len(fits) == 1:
        if header is not None and header != fits[0]:
            sorular.append(Soru(nerede="çizim", ne="birim",
                                ayrinti=f"$INSUNITS {header:g} mm/birim diyor, duvar kalınlığı {fits[0]:g} mm/birim diyor; "
                                        f"geometri kullanıldı (GEÇİCİ)"))
        return fits[0]
    if header is not None and header in fits:
        return header
    sorular.append(Soru(nerede="çizim", ne="birim",
                        ayrinti=f"duvar kalınlığı medyanı {med:g} birim; birim belirsiz (adaylar {fits})"))
    return None


def _floor_no(title: str) -> int | None:
    t = title.upper()
    if "ZEMİN" in t or "ZEMIN" in t:
        return 0
    if "BODRUM" in t:
        return -1
    m = re.search(r"(\d+)\s*\.?\s*KAT", t)
    return int(m.group(1)) if m else None


def _quad_lines(p: _Poly) -> list[list[float]]:
    """The two long, parallel faces of a wall as drawing-unit line segments."""
    pts = p.pts
    edges = [(pts[i], pts[(i + 1) % len(pts)]) for i in range(len(pts))]
    edges.sort(key=lambda e: -math.hypot(e[1][0] - e[0][0], e[1][1] - e[0][1]))
    return [[a[0], a[1], b[0], b[1]] for a, b in edges[:2]]


def oku(yol: str | Path, denizlik_m: float | None = None) -> ReadResult:
    """Read a draft plan. `denizlik_m`: DECLARED window sill height (architect decision, e.g. from proje.yaml).
    Without it, sills are not invented: windows sit at floor level, marked GEÇİCİ, with one question each."""
    doc = ezdxf.readfile(str(yol))
    sorular: list[Soru] = []
    polys, texts = _collect(doc)

    # 1) frames: polygons that fully contain >= 3 polygons, among them elongated ones running in at least two
    #    directions. (A wall also contains polygons — its openings — but those are all parallel to it.)
    for p in polys:
        inner = [q for q in polys if q is not p and p.geom.contains(q.geom)]
        dirs = {round(q.angle / 15.0) % 12 for q in inner
                if q.sides[0] > 0 and q.sides[1] / q.sides[0] >= WALL_MIN_ASPECT}
        if len(inner) >= 3 and len(dirs) >= 2:
            p.kind = "frame"
    frames = [p for p in polys if p.kind == "frame"]
    # nested frames: keep the innermost (a frame that contains another frame is a sheet border)
    frames = [f for f in frames if not any(g is not f and f.geom.contains(g.geom.centroid) for g in frames)]
    for p in polys:
        if p.kind == "frame" and p not in frames:
            p.kind = "border"

    rest = [p for p in polys if not p.kind]
    elongated = [p for p in rest if p.sides[0] > 0 and p.sides[1] / p.sides[0] >= WALL_MIN_ASPECT]
    mm = _infer_unit(elongated, int(doc.header.get("$INSUNITS", 0)), sorular)
    if mm is None:
        return ReadResult({"birim_metre": None, "kat": [], "pafta": []}, sorular)

    # 2) walls vs openings: an elongated polygon inside another elongated polygon is an opening
    for p in elongated:
        host = [q for q in elongated if q is not p and q.geom.area > p.geom.area
                and q.geom.buffer(_EPS).intersection(p.geom).area >= OPENING_INSIDE_RATIO * p.geom.area]
        p.kind = "opening" if host else "wall"
    # 3) columns: compact and column sized
    for p in rest:
        if not p.kind and p.sides[0] > 0 and p.sides[1] / p.sides[0] < COLUMN_MAX_ASPECT \
                and p.sides[1] * mm <= COLUMN_MAX_SIDE_MM:
            p.kind = "column"
    unknown = [p for p in rest if not p.kind]

    if not frames:
        sorular.append(Soru(nerede="çizim", ne="pafta", ayrinti="kat planı çerçevesi bulunamadı; tüm çizim tek kat sayıldı"))
        allg = unary_union([p.geom for p in polys]).envelope
        frames = [_Poly(list(allg.exterior.coords)[:-1], allg, kind="frame")]

    katlar, paftalar = [], []
    used_nos: set[int] = set()
    for fi, fr in enumerate(sorted(frames, key=lambda f: f.geom.bounds[0])):
        own = [p for p in polys if p.kind in ("wall", "opening", "column") and fr.geom.contains(p.geom.centroid)]
        ftexts = [t for t in texts if fr.geom.contains(Point(t.x, t.y))]
        walls = [p for p in own if p.kind == "wall"]
        if not walls:
            sorular.append(Soru(nerede=f"pafta {fi}", ne="duvar", ayrinti="çerçevede duvar yok; pafta atlandı"))
            continue
        titles = [t for t in ftexts if _TITLE.search(t.text)]
        title = max(titles, key=lambda t: t.y).text if titles else None
        no = _floor_no(title) if title else None
        if no is None or no in used_nos:
            sorular.append(Soru(nerede=title or f"pafta {fi}", ne="kat numarası",
                                ayrinti="başlıktan kat numarası okunamadı ya da tekrar ediyor"))
            no = None
        else:
            used_nos.add(no)
        kid = f"K{fi}"
        wall_union = unary_union([w.geom for w in walls])
        bx0, by0, bx1, by1 = wall_union.bounds

        duvar = [{"kimlik": f"{kid}.G{j:03d}", "kalinlik_cm": w.sides[0], "govde_cm": w.sides[0],
                  "katman_cm": [w.sides[0]], "aci": w.angle, "cizgiler": _quad_lines(w), "kaynak": "cizili"}
                 for j, w in enumerate(walls)]
        kolon = [{"kimlik": f"{kid}.KL{j:02d}", "merkez": [c.geom.centroid.x, c.geom.centroid.y],
                  "kisa_cm": c.sides[0], "uzun_cm": c.sides[1], "aci": c.angle, "kaynak": "cizili"}
                 for j, c in enumerate(p for p in own if p.kind == "column")]

        # openings + nearest unused tag (greedy by distance; unmatched -> no height -> question in adaptor)
        openings = [p for p in own if p.kind == "opening"]
        tags = [(t, _TAG.match(t.text)) for t in ftexts]
        tags = [(t, m) for t, m in tags if m]
        pairs = sorted(((Point(t.x, t.y).distance(o.geom.centroid) * mm, oi, ti)
                        for oi, o in enumerate(openings) for ti, (t, _) in enumerate(tags)), key=lambda x: x[0])
        o_tag: dict[int, int] = {}
        taken: set[int] = set()
        for d, oi, ti in pairs:
            if d > TAG_MAX_DIST_MM or oi in o_tag or ti in taken:
                continue
            o_tag[oi] = ti
            taken.add(ti)
        bosluk = []
        for oi, o in enumerate(openings):
            r = math.radians(o.angle)
            b = {"kimlik": f"{kid}.BS{oi:03d}", "genislik_cm": o.sides[1],
                 "orta": [o.geom.centroid.x, o.geom.centroid.y], "aci": o.angle, "yon": [math.cos(r), math.sin(r)],
                 "tur": {"deger": "dograma"}, "yukseklik_cm": {"deger": None}, "denizlik_cm": {"deger": None},
                 "dograma_cinsi": {"deger": None}}
            if oi in o_tag:
                _, m = tags[o_tag[oi]]
                cins = "kapi" if m.group(1).upper() == "K" else "pencere"
                h_mm = float(m.group(3).replace(",", ".")) * 10.0
                b["yukseklik_cm"] = {"deger": h_mm / mm}
                b["dograma_cinsi"] = {"deger": cins}
                if cins == "pencere" and denizlik_m is not None:
                    b["denizlik_cm"] = {"deger": denizlik_m * 1000.0 / mm, "kaynak": "beyan"}
                elif cins == "pencere":
                    sorular.append(Soru(nerede=f"{kid}:{b['kimlik']}", ne="denizlik",
                                        ayrinti="pencere denizlik yüksekliği planda yazılı değil; zemin kotunda modellendi (GEÇİCİ)"))
            bosluk.append(b)

        # rooms: holes of the load-bearing body (walls + columns — a corner column closes the corner between two
        # wall bodies), after a small morphological closing (half the median wall thickness) for drawing gaps.
        # Door-sized gaps do not close. Mitre joins keep rectilinear corners exact.
        # Names come from texts inside the hole; area labels are ignored.
        r_close = statistics.median(w.sides[0] for w in walls) / 2.0
        body = unary_union([wall_union] + [p.geom for p in own if p.kind == "column"])
        closed = body.buffer(r_close, join_style=2).buffer(-r_close, join_style=2)
        bolge = []
        polys_in = list(closed.geoms) if hasattr(closed, "geoms") else [closed]
        holes = [Polygon(h) for g in polys_in for h in g.interiors]
        for j, h in enumerate(holes):
            names = [t.text.strip() for t in ftexts
                     if h.contains(Point(t.x, t.y)) and not _AREA.match(t.text) and not _TAG.match(t.text)
                     and not _TITLE.search(t.text) and t.text.strip()]
            ad = {"deger": names[0], "kaynak": "metin"} if len(names) == 1 else {"deger": None, "kaynak": "yer_tutucu"}
            if len(names) > 1:
                sorular.append(Soru(nerede=f"{kid}.B{j:02d}", ne="mahal sınırı",
                                    ayrinti=f"tek kapalı bölgede {len(names)} mahal adı ({', '.join(names)}); "
                                            f"ayırıcı duvar çizilmemiş — bölünmedi"))
            bolge.append({"kimlik": f"{kid}.B{j:02d}", "sinir": [list(c) for c in h.exterior.coords][:-1],
                          "delikler": None, "ad": ad})

        katlar.append({"kat_no": no, "kimlik_on": kid, "pafta_adi": title, "kot_m": {"deger": None},
                       "yukseklik_m": {"deger": None}, "oteleme": {"deger": None, "_bbox": (bx0, by0, bx1, by1)},
                       "duvar_govde": duvar, "kolon": kolon, "bosluk": bosluk, "bolge": bolge, "merdiven_kova": []})
        x0, y0, x1, y1 = fr.geom.bounds
        paftalar.append({"ad": {"deger": title}, "kat_no": {"deger": no}, "kutu": [x0, y0, x1, y1]})

    # storey alignment: bounding-box centre of the wall union, relative to the lowest floor.
    # This is an ASSUMPTION (column-anchor alignment is on the roadmap) -> question for every upper floor.
    if katlar:
        ref = min(katlar, key=lambda k: (k["kat_no"] is None, k["kat_no"] or 0))
        rx0, ry0, rx1, ry1 = ref["oteleme"]["_bbox"]
        rcx, rcy = (rx0 + rx1) / 2, (ry0 + ry1) / 2
        for k in katlar:
            x0, y0, x1, y1 = k["oteleme"].pop("_bbox")
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            k["oteleme"]["deger"] = [-rx0 - (cx - rcx), -ry0 - (cy - rcy)]
            if k is not ref:
                sorular.append(Soru(nerede=k["pafta_adi"] or k["kimlik_on"], ne="kat hizalaması",
                                    ayrinti="katlar duvar zarfının merkezinden hizalandı (GEÇİCİ); kolon çapası yol haritasında"))

    rapor = {"cokgen": len(polys), "cerceve": len(frames), "duvar": sum(p.kind == "wall" for p in polys),
             "bosluk": sum(p.kind == "opening" for p in polys), "kolon": sum(p.kind == "column" for p in polys),
             "siniflanamayan": len(unknown), "mm_birim": mm}
    if unknown:
        sorular.append(Soru(nerede="çizim", ne="sınıflanamayan geometri",
                            ayrinti=f"{len(unknown)} kapalı çokgen duvar/boşluk/kolon/çerçeve sınıfına girmedi (elenmedi, raporlandı)"))
    return ReadResult({"birim_metre": 1000.0 / mm, "kat": katlar, "pafta": paftalar,
                       "kaynak_dosya_adi": Path(yol).stem}, sorular, rapor)
