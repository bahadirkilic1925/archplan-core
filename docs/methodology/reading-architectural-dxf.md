# Reading Architectural DXF Reliably

Architectural DXF deliveries are drawings made for people to look at, not data files. One modelspace often holds floor plans, sections, elevations, a roof plan and a site plan side by side, sometimes with structural, plumbing and revision copies of the same plans. Layer names follow no standard. Text lives in at least seven entity types, blocks hide geometry, and unit headers lie. The same intent ("this is the roof outline") can be encoded half a dozen ways in one file.

A reader that trusts any single encoding will be wrong without noticing. This document describes the discipline used to read such files well enough to compare extracted values at 1 mm, and to tell a reader failure from a data failure or a metric failure.

**Core law.** An architectural element is never encoded only one way. A value read from one channel is an **estimate**. When two channels with **independent sources** agree, it is **data**. Only data enters a 1 mm comparison.

The pipeline:

```
clean (1) → split sheets and VERIFY the split (2) → collect broadly (3)
→ don't trust layer names (4) → open blocks (5) → infer units (6)
→ match text loosely, then TEST (7) → reconcile channels (8)
→ test the metric itself (9) → record what was learned (10)
```

Code examples use [ezdxf](https://ezdxf.mozman.de/).

---

## 1. Pre-cleaning and coordinate traps

Run a hygiene pass before reading. Skip it, and every later count runs on dirty data while the error source stays invisible.

### 1.1 Coordinate traps

| Trap | Symptom | Fix |
|---|---|---|
| **OCS / extrusion.** Mirrored LWPOLYLINE, CIRCLE, ARC or TEXT has `e.dxf.extrusion == (0,0,-1)`; raw `dxf.center` / `get_points()` are in OCS, not WCS. | Contours that should coincide come out mirrored; X signs inverted. | Use `make_path()` (yields WCS) or `OCS(e.dxf.extrusion).to_wcs(...)`. |
| **Residual Z.** 2D delivery with Z = 1e-8 or a real level value on vertices. | 3D distances drift by millimetres. | Project to XY; flag the file if the \|Z\| spread exceeds tolerance. |
| **Huge coordinates.** A forgotten copy 1e6+ units from the main drawing. | Extents explode; unit inference (6.2) and sheet clustering (2.1) collapse. | Separate outlier clusters; take extents from the main cluster only. |

```python
import ezdxf.path as ep
p = ep.make_path(e)                # handles OCS→WCS
xy = [(v.x, v.y) for v in p.flattening(0.1)]
# Flattening distance (sagitta) is in drawing units: for mm comparisons keep it
# below the equivalent of 0.1 mm (0.01 in a cm drawing).
```

### 1.2 Hygiene pass: one sweep, four reports

| Check | Rule |
|---|---|
| DEFPOINTS layer | DIMENSION definition points: not contour/count candidates, but keep them as position hints for hand-drawn dimensions (3.3). |
| Off / frozen layers | `layer.is_off()` / `layer.is_frozen()`: the entity exists but does not print. Report two inventories: visible and all. |
| Zero-length / degenerate | Drop LINEs with start == end and single-vertex polylines; report the count. They also crash `edges_from_entities_2d` (3.1). |
| Duplicate geometry | A wall drawn twice turns 12 doors into 14. Reduce to one with a rounded signature; report the count dropped. |

```python
def signature(e, r=0.5):                  # r: rounding tolerance, drawing units
    if e.dxftype() == 'LINE':
        a = (round(e.dxf.start.x / r), round(e.dxf.start.y / r))
        b = (round(e.dxf.end.x / r),   round(e.dxf.end.y / r))
        return ('LINE',) + tuple(sorted((a, b)))
    if e.dxftype() == 'INSERT':
        return ('INSERT', e.dxf.name,
                round(e.dxf.insert.x / r), round(e.dxf.insert.y / r),
                round(e.dxf.rotation, 1))
    # other types: type + rounded bbox corners is sufficient
```

---

## 2. Sheet separation, classification and verification

Until the sheets (*pafta*) in one modelspace are separated, no value can carry a "which sheet" label. In field measurements the largest source of failure was not reading but **extraction**. Order: frame → gap clustering → title → signature → extraction verification → duplicate-set selection → input/answer check.

### 2.1 Splitting

1. **A frame wins.** Closed rectangular LWPOLYLINEs with 4–5 vertices covering a meaningful share of the drawing are title-blocked sheet frames. One frame = one sheet; assign entities by bbox containment.
2. **No frame: cluster by gaps.** Project entity boxes onto X; large gaps in the gap histogram separate sheets. Repeat on Y within each column. The threshold is a multiple of the median entity size, not an absolute number.
3. **An outlier cluster is not a sheet.** Small clusters disproportionately far from the main ones go to a "leftover geometry" report (the 1.1 case).

```python
from ezdxf import bbox
cache = bbox.Cache()                      # one pass, shared by all stages
def box(e): return bbox.extents([e], cache=cache)
```

### 2.2 Title matching and the proximity rule

Candidates are texts inside the sheet bbox plus a strip just below it (~20% of sheet height). Score = text-height z-score (titles are large) + position (bottom-centre band) + the Section 7 pattern matches. The top score is the title; if the runner-up is close, carry both under **CONFLICT** rather than choosing silently.

> **Proximity rule (applies everywhere).** In any "nearest" match the threshold is a multiple of the **local text height** (e.g. 2×h), not an absolute mm distance. This covers LEADER↔text (3.2), TEXT↔dimension line (3.3), title↔sheet and tag↔opening, and stays valid when the scale changes.

### 2.3 Classification signatures (title is a hint, signature decides — see 7.3)

| Sheet | Strong signatures |
|---|---|
| Floor plan | Wall-pair network in both axes; door swing arcs; room-name text (living room, kitchen, WC, room); stair tread sequence |
| Section (*kesit*) | Vertical floor repetition; HATCH on cut elements; a column of levels (*kot*) on one vertical, as blocks or text; foundation line |
| Elevation (*görünüş*) | Rectangular window grid; **no** interior wall pairs; ground line with a level column at the side |
| Roof plan | One large outer contour; ~45° hip/ridge lines meeting it; slope text (`%` or arrow); chimney blocks |
| Site plan | North-arrow block; parcel boundary; building footprint small relative to the sheet; road/neighbour lines |

Sections have a third channel: the section line/arrow on the **plan** sheet, with single-letter TEXT at its ends, whose letter must match the section title (channel C in Section 8).

### 2.4 Extraction verification: swallowing and cutting (before any reading)

Splitting has two measured failure modes, both of which invalidate everything downstream:

| Failure | Mechanism | Measured case |
|---|---|---|
| **Swallow** | A neighbour's title was not recognised, so the boundary is drawn at its far gap and the cell absorbs it. | A "ground floor plan" cell was 36.17 m wide; the building was 8.26 m. The cell wrapped two plans. |
| **Cut** | The boundary runs through the sheet. | Only the bottom 5.7–5.9 m of a roof sheet was extracted, in two projects. |

**Cut signature.** Content ends only ~5–15 cm (real-world) from the cell edge **and** a cell with hundreds of objects lies just beyond it. Real sheet boundaries have a clearly larger margin; calibrate it per office (`sheet_margin`). In both measured cases content ended 5 cm and 15 cm from the top edge.

**Cut or blind reader? The cell-to-contour ratio.** When a contour is smaller than expected:

| Situation | Signature |
|---|---|
| Sheet **cut** | cell ≈ contour (content FILLS the cell) |
| Reader **too narrow** | cell ≫ contour (content sits INSIDE the cell) |

In three measured cases cells were 11.78–15.47 m and contours 6.70–7.20 m: the sheets were complete and the defect was in reading. This ratio refuted two diagnoses that had been labelled "cut".

> Diagnose a cut only when content fills the cell. Otherwise keep looking in the reading channels (3.1).

**Swallow signature.** Cell size exceeds the plausible `building_long_side` range (6.2), **or** the cell contains more than one title-sized text.

Every cell must pass (a) the edge-margin test and (b) the size-plausibility test. Suspects are flagged as split/merge candidates and cross-checked against the number of titles inside.

> **Meta rule: first ask "is the data there?"** When something cannot be found, suspect extraction before the reader, and check the same target with a second method. **Partial-match signature:** if one dimension matches the target and the other is truncated, the data is **missing**, not weakly read. Field example: the longest edge-mined chain was 10.66 × 4.85 m; the width matched the office's own roof edge (10.80), the height stopped at 4.85 — the sheet had been cut horizontally. Because this test was skipped, three reading channels were added (LINE ring, parapet layer, layer spread) and two gained nothing; the data was never there. Pass 2.4 before 3.1.

### 2.5 Duplicate sets

In 6 of 26 measured projects, one floor title appeared in several cells (in one, "ground floor plan" ×3 across eight cells 45–50 m wide). Offices draw architectural, formwork, plumbing and revision sets side by side.

- **Cell count ≠ floor count.** Floors are separated by **different** titles; the same title means a duplicate candidate.
- **Detect duplicates by content fingerprint, not name:** (set of levels, outer-contour width/height, top N of the INSERT name histogram).
- **Choose the architectural set by signature score:**

| Signal | Architectural | Others |
|---|---|---|
| Room-name density | high | low |
| Opening tags (`K3(100/210)`, `P2(150/120)`) | present | absent |
| Rebar / stirrup / formwork / setting-out / waste water / clean water vocabulary (DONATI, ETRİYE, KALIP, APLİKASYON, PİS SU, TEMİZ SU) | absent | present |

On a tie, do not choose: ask the user (Section 10) and record the answer as the office's `set_layout`.

### 2.6 Input/answer separation and leakage

One DXF often holds the production **input** (typically floor plans) next to the **exam answer** (sections, elevations, roof). A misclassification leaks the answer into the input. That error appears in **no percentage** — it falsifies the measurement itself.

Measured case: an office titled its roof sheet "TERRACE PLAN" (*TERAS PLANI*); the pattern latched onto "PLAN" and counted it as a floor plan, so it went into production's input. This happened in three projects and went unnoticed for hours.

1. **Asymmetric rule.** If classification is ambiguous, assign the sheet to the **answer** side. Losing an answer weakens a measurement; leaking it into the input makes it false.
2. **Mandatory leakage check.** List every title entering the input and search for answer stems (section, elevation, roof, terrace, silhouette — KES, CEPHE, GÖRÜNÜŞ, ÇATI, TERAS, SİLÜET). Any match stops production and is shown to the user.
3. No classification pattern enters production without the 7.4 negative-neighbour test.
4. Write `input=[titles] / answer=[titles]` into the report. Visibility is the antidote to leakage.

---

## 3. N encodings of the same element

**Step 0: did 2.4 pass?** If not, don't hunt for contours — the likeliest reason for not finding one is a cut or swallowed sheet.

Search the **whole** list; stopping at the first match produces errors like "no contour on 10 of 22 sheets".

`ezdxf.path.make_path(e)` reduces LWPOLYLINE, POLYLINE, ARC, CIRCLE, ELLIPSE and SPLINE to one WCS `Path` type (HATCH boundaries: `ezdxf.path.from_hatch(h)`); compute area/length via `ezdxf.math.area(p.flattening(d))`. The lists say **where** to look; `make_path` says **how** to treat what you find.

### 3.1 Closed contour / outline (roof, footprint, room boundary)

| # | Encoding | Query | Trap |
|---|---|---|---|
| 1 | Closed LWPOLYLINE | `msp.query('LWPOLYLINE[closed==1]')` | May have `closed==0` with coincident ends — test closure on geometry, not the flag |
| 2 | Open LWPOLYLINE, ends coincide | filter `not e.closed` in Python | Bulge segments are arcs — use `make_path` + flattening |
| 3 | Legacy POLYLINE (2D/3D) | `msp.query('POLYLINE')` | Reach vertices via `virtual_entities()` |
| 4 | End-to-end LINE/ARC chain | stitch with edge-mining (below) | 1–5 mm gaps are normal; pass a `gap_tol` calibrated per office |
| 5 | HATCH boundary path | `for path in hatch.paths:` | Outer vs inner: `path.path_type_flags` (external bit) |
| 6 | Geometry inside an INSERT | open the block (Section 5) | `virtual_entities()` handles scale/mirror/rotation |
| 7 | SOLID / 3DFACE | `msp.query('SOLID 3DFACE')` | Vertex order is 1-2-4-3 (DXF legacy) |

Chain stitching, e.g. a flat roof drawn in plain LINEs:

```python
from ezdxf import edgeminer as em, edgesmith as es

# TRAP (field-measured): a bracketed filter applies to ALL types in the query and
# only sees real DXF attributes ('closed' is a Python property), so
# 'LINE ARC LWPOLYLINE[closed==0]' SILENTLY returns 0 results. Separate the types,
# and drop zero-length LINEs (edges_from_entities_2d raises
# `ValueError: no points given` on them).
cand = [e for e in msp.query('LINE ARC')
        if e.dxftype() != 'LINE'
        or (e.dxf.start - e.dxf.end).magnitude > 1e-6]
cand += [e for e in msp.query('LWPOLYLINE') if not e.closed]

edges = list(es.edges_from_entities_2d(cand, gap_tol=5.0))  # drawing units!
deposit = em.Deposit(edges)
loops = em.find_all_loops(deposit)
# No loops: em.find_all_simple_chains(deposit) gives open chains. If the longest
# chain's ends are close, treat it as "approximately closed" and FLAG it. If ONE
# bbox dimension matches expectation and the other is short → back to 2.4.
```

**Verification.** Area and bbox must be the expected size (a roof ≈ floor-plan footprint ± eave). If not, the channel is wrong — or go back to 2.4.

**Flat roofs.** The outer edge is often a parapet on a wall/plaster layer (`DUVAR` / `SIVA`), not on a roof layer. Layers **rank** candidates; they never eliminate them (Section 4). Mandatory order: (1) collect closed or closable candidates from **all** layers in the sheet bbox; (2) apply the plausibility test (6.2 building side; footprint ± eave); (3) use layer names only to rank tied survivors. Field counter-example (filtering by layer first): four candidates, all strips rather than the building (3.26×14.71, 3.30×24.28, 2.55×8.20 m — lift-shaft and water-tank walls), all rejected by plausibility. The rule was right; the order was reversed.

**Concentric rings (field-measured).** Office roof plans draw 1–5 concentric rings (gutter bands 3–66 cm). Three "which ring is the edge?" rules on an 11-case panel — innermost, outermost, and an arbiter (closest to layer spread) — each scored 7/11 **on different case sets**. That is a trade-off, not an improvement; ring semantics change between projects and no global rule exists.

> Report inner and outer rings **separately**; if they differ beyond tolerance, label the result **CONFLICT**. Decide only when an independent third channel (layer spread, hip bounding box, gutter level on an elevation) agrees with one; otherwise report "not measurable" under CONFLICT.

**Layer-merging trap (field-measured).** An office split one roof across `CATI` + `ÇATI` + `Çatııı` + `OLUK` (gutter); `OLUK` measured exactly 7.60 m, the building size from the section. Normalisation (4.1) gathers these into one bucket, inviting "merge them all". All three merge variants regressed (denominator 12; metric: the 9.4 physical-validity test):

| R0 current (single ring) | R1 bbox of all roof layers | R2 largest closed ring | R3 bbox of roof LINEs |
|---|---|---|---|
| 2/12 | 1/12 | 1/12 | 1/12 |

> Normalisation widens the **candidate pool**; it does not solve **contour selection**. Never merge candidates (a bbox union swallows gutters, chimneys, services); test each separately for plausibility.

### 3.2 Text: seven channels

Every text search walks **all** of these:

```python
def all_texts(sp):
    """(text, position, layer, channel) — sp: modelspace/paperspace/block."""
    out = []
    for e in sp.query('TEXT'):
        out.append((e.dxf.text, e.dxf.insert, e.dxf.layer, 'TEXT'))
    for e in sp.query('MTEXT'):
        out.append((e.plain_text(), e.dxf.insert, e.dxf.layer, 'MTEXT'))
    for ins in sp.query('INSERT'):
        for a in ins.attribs:                       # level-marker blocks!
            out.append((a.dxf.text, a.dxf.insert, ins.dxf.layer, 'ATTRIB'))
    for d in sp.query('DIMENSION'):
        ovr = d.dxf.get('text', '')     # ''/'<>': measured; anything else: OVERRIDE
        if ovr not in ('', '<>'):
            out.append((ovr, None, d.dxf.layer, 'DIM_OVERRIDE'))
        blk = d.get_geometry_block()
        if blk is not None:
            for t in blk.query('TEXT MTEXT'):
                s = t.plain_text() if t.dxftype() == 'MTEXT' else t.dxf.text
                out.append((s, None, d.dxf.layer, 'DIM_RENDER'))
    for m in sp.query('MULTILEADER MLEADER'):
        try:
            out.append((m.context.mtext.default_content, None,
                        m.dxf.layer, 'MLEADER'))
        except AttributeError:
            pass                         # may be a block-content mleader
    return out
```

| Trap | Explanation |
|---|---|
| LEADER has no text | The text is a separate MTEXT near the arrowhead — match by the 2.2 proximity rule. |
| Raw MTEXT | `e.dxf.text` is full of format codes (`{\fArial\|b0;...}`, `\P`); always use `plain_text()`. |
| ATTDEF ≠ ATTRIB | ATTDEF is the definition template; the value is in the INSERT's `attribs`. If the office never filled it in, the template text is the data. |
| DIM override | A hand-typed value can diverge from the measured one. Report both — the conflict is a finding (Section 8). |
| Text inside a block | Invisible until the INSERT is opened (Section 5). |

### 3.3 Dimensions and levels

| Encoding | How to find | Verification |
|---|---|---|
| DIMENSION | `query('DIMENSION')` + both DIM channels + `dim.get_measurement()` (drawing units for linear types; radians for angular — filter by `dim.dimtype`) | written ÷ measured = sheet scale (6.3) |
| Hand dimension (LINE + TEXT) | Short perpendicular ticks on the dimension layer + aligned TEXT; DEFPOINTS as hints | Bind TEXT to the nearest line pair (2.2); measure and compare |
| Level block (INSERT + ATTRIB) | `ins.get_attrib('KOT')` or `[+±\-]\d` across attribs | In a section, block Y must rise monotonically with level values |
| Level as plain TEXT | The loose LEVEL pattern (7.1) | Several levels on one vertical → floor heights plausible (2.4–3.7 m)? |

### 3.4 Repeated elements (doors, windows, chimneys, columns)

| Encoding | Counting |
|---|---|
| INSERT | Frequency by block name; include nested blocks (Section 5); drop duplicates by the 1.2 signature |
| Exploded lines | Geometric signature: door = ~90° arc + touching line; window = 2–4 short parallels in a wall opening |
| Both, in one file | Count separately; overlay exploded clusters on INSERT bboxes and drop duplicates |
| Opening tag | Numeric (`K3(100/210)`) **and** descriptive ("PVC joinery", "steel door") tags are both channels |

**Rule:** never give a door/window count from one channel. Report INSERT, exploded-signature and tag counts separately; a mismatch is a finding.

---

## 4. Not trusting layer names

A layer name is a **hint**, not a filter.

### 4.1 Turkish normalisation

Always compare in normalised form:

```python
import re, difflib
_TR = str.maketrans('çğıöşüÇĞİÖŞÜ', 'cgiosuCGIOSU')

def tnorm(s: str) -> str:
    s = s.replace('İ', 'I').replace('ı', 'i')   # dotted/dotless I: BEFORE translate
    s = s.translate(_TR).upper()
    return re.sub(r'[^A-Z0-9]+', '', s)          # drop separators too

def similar(a: str, b: str, threshold=0.8) -> bool:   # catches 'CATIII' ~ 'CATI'
    return difflib.SequenceMatcher(None, tnorm(a), tnorm(b)).ratio() >= threshold
```

`ÇATI`, `catı`, `Çatııı` all gather around `CATI` ("roof"). Below 0.8, false marriages such as `KAT` ("floor") ↔ `CATI` begin. Calibrate per office (Section 10), and beware the default-argument trap (6.3) when sweeping. Normalisation only widens the pool; it never merges candidates (3.1).

### 4.2 Never eliminate by prefix

Prefixes such as `S-`, `SD-`, `Ş-` change meaning between offices (`S-` is structural in one, plaster in another; in one project `S-mahya` held a water tank). Use a prefix only as a +1 scoring hint; never write `if layer.startswith('S-'): continue`.

**A violation is silent (field-measured).** Walls sat on `DUV` (417 LINEs) and `SIVA-` (251 LINEs). The filter wanted a `DUVAR`/`WALL` prefix; `"DUV".startswith("DUVAR")` is False, so 12 wall segments remained in the whole file. A fill metric read 0.999, so no warning fired; the building outline shrank to 1.76 × 0.81 m and roof generation failed its robustness test, while plan generation from the same file drew 73 walls. Two channels diverged silently.

> After any layer filter, report the **eliminated** side: object counts before/after and the names of eliminated layers. A filter that discards most of the pool is a **warning** — only this number separates "found few" from "filtered wrongly". A fill metric of what survived cannot be an elimination guard (the 0.999 case). Abbreviations (`DUV`, `DVR`, `SIVA-`) fail word tests too; leave the decision to the geometric signature (4.4).

### 4.3 Verify against content

```python
def layer_profile(msp, layer):
    ents = msp.query(f'*[layer=="{layer}"]')
    return {
        'n': len(ents),
        'types': {t: sum(1 for e in ents if e.dxftype() == t)
                  for t in {e.dxftype() for e in ents}},
        # + bbox, total line length, dominant angles
    }
```

Does a "roof" layer contain long ~45° lines or a large closed contour? Is a "wall" layer dominated by constant-spacing parallel pairs? If not, reclassify and **flag** it (`S-mahya` = circle + short lines + `V=nn m³` text → water tank).

### 4.4 Geometric signature replaces the name

| Signature | Likely element |
|---|---|
| ~45° line, long at sheet scale, joined to a contour corner | hip / sloping ridge |
| Ring/strip concentric with the contour at constant offset | gutter band / eave |
| Long parallel pair, constant 10–40 cm spacing | wall |
| ~90° arc + touching line in a wall opening | door leaf |
| Row of short perpendicular lines + aligned numeric TEXT | hand-drawn dimension chain |

### 4.5 No signature ≠ no element

A flat roof was "unreadable" because it had no hip and no ridge — which flat roofs never have. A signature set may not cover a legitimate subtype (flat, mono-pitch, mixed). Before saying "not found", try subtype signatures (parapet, no slope arrow, plain contour), and flag what remains out of scope as a **metric** error (9.2), not a production error.

---

## 5. Block blindness

### 5.1 `virtual_entities()` vs `explode()`

| | `virtual_entities()` | `explode()` |
|---|---|---|
| Modifies document | No (virtual copies) | Yes — the INSERT is gone, no undo |
| Transforms | Applied | Applied and written |
| Use | **Default for reading, counting, measuring** | Only on a writable copy, when export needs it |

### 5.2 Nested INSERTs need recursion

```python
def open_block(ins, depth=0):
    if depth > 8:                  # broken files may contain cyclic references
        return
    for e in ins.virtual_entities():
        if e.dxftype() == 'INSERT':
            yield from open_block(e, depth + 1)
        else:
            yield e                # transforms already applied
```

Negative scale = mirrored block; arc directions may flip, so use absolute areas.

### 5.3 ATTRIBs

Read `ins.attribs`; if empty, check the ATTDEFs in the block definition — some offices never fill values, so template text is the data.

### 5.4 Invisible-block traps

| Trap | Detection | Consequence |
|---|---|---|
| **XREF** | `doc.blocks[name].block.dxf.flags & 4` | Definition is in an external file; in an unbound delivery the geometry is **absent** and counts are silently short. Always report XREF presence. |
| **ACAD_PROXY_ENTITY** | count of `msp.query('ACAD_PROXY_ENTITY')` > 0 | ADT/Revit exports deliver walls and doors as proxies. Try `ezdxf.proxygraphic`; report the undecodable remainder as **lost geometry**. |

### 5.5 Noticing lost geometry

Compare (a) raw modelspace counts with (b) counts after opening every INSERT. If "doors = 0" but the opened inventory has door-signature clusters, either blocks were never counted or everything was exploded — fall back to the multi-channel count (3.4).

---

## 6. Units and scale

### 6.1 `$INSUNITS` can lie

Treat `doc.header.get('$INSUNITS', 0)` as a **hypothesis**. 0 (unitless) is common; some offices declare 4 (mm) and draw in cm.

**The stamp you write is a claim too (field-measured).** A production step hard-coded `$INSUNITS = 5` (cm), but one input used 1 unit = 1 m. Measured collapse: stamp cm → factor 100 → every dimension ÷100 → contour fails the 2.00 m lower bound → block 0, ring 0, "unreadable". With m = 1.0 the same file gave block 1, ring 4 and a contour. The notes file said **nothing** about the collapse and reported normal-looking values.

> Derive the output unit stamp from the input's unit; never hard-code it. If stamp and geometry diverge, every later read is silently off by 100×. Put the written stamp through the 6.2 plausibility test: does your building's side fall in 3.5–43.4 m? (One archive project in 29 had metre input; "every metre input loses its roof" is a hypothesis, not a rule — one case is not a rule.)

### 6.2 Infer the unit from the drawing

```python
RANGE = {            # (min, max) — real-world metres
    'door_width': (0.70, 1.20),
    'floor_height': (2.40, 3.70),
    'building_long_side': (6.0, 60.0),
}
def guess_unit(measured, element):
    lo, hi = RANGE[element]
    for name, k in (('m', 1.0), ('cm', 100.0), ('mm', 1000.0)):
        if lo * k <= measured <= hi * k:
            return name
    return None
```

At least **two** element types must agree; otherwise flag "unit ambiguous" and keep the file out of mm comparisons. Measure on outlier-cleaned extents (1.1).

### 6.3 Different scales in one file

A 1/50 plan and a 1/20 detail can share a file.

- Split sheets (2.1) and compute scale **per sheet**.
- With DIMENSIONs: `scale = float(written) / dim.get_measurement()`; take the median; an outlier suggests an override (3.2).
- Without: apply 6.2 per sheet; a `1/50` in the title is a third channel (Section 8).

> **Threshold-sweep trap (Python, field-measured).** In `def f(x, threshold=THRESHOLD):` the default binds when `def` runs; changing the module constant later does **not** change it. Always pass the parameter in the call: `f(x, threshold=0.7)`. If three values give identical results, question the measurement before the threshold (9.2, item 2).

---

## 7. Text-matching patterns

### 7.1 Start loose, narrow by measurement

A first pattern never requires separators, spaces or suffixes. Log what it catches, inspect the distribution, then narrow. From the archive: expecting `A-A KESİTİ` ("section A-A") missed `AA KESİTİ` in 3 of 39 files; expecting `±0.00` missed `±0.00 (G.K.:+100.00)` in 24 of 36 fragments.

```python
# Section title — separator optional; the stem KES is enough (KESİTİ/KESIT/KESİDİ):
SECTION = re.compile(r'\b([A-Z])\s*[-–—]?\s*\1\b.{0,20}?KES[İI]', re.I)
# On tnorm'ed text, even looser: r'([A-Z])\1.{0,20}KESI'

# Roof/terrace sheet title — tolerant of a missing letter; EXCLUDES a KAT neighbour:
ROOF = re.compile(r'\b(CATI?|ÇATI?|CAT|TERAS)\b(?!.{0,12}\bKAT)\s*.{0,30}?PLAN', re.I)
# 'ÇAT PLANI', 'TERAS PLANI Ö: 1/50'       → caught
# 'TERAS KAT PLANI' (a terrace FLOOR plan) → REJECTED (7.4 negative neighbour)

# Level — robust to wrapping; extract ALL levels on the line:
LEVEL = re.compile(r'[+±\-]\s*\d{1,3}[.,]\d{2}')
# '±0.00 (G.K.:+100.00)' → ['±0.00', '+100.00']. Decide which is the datum from
# CONTEXT (a G.K./GK hint, position, repetition count), not from the text.
```

### 7.2 Principles

| Principle | Why |
|---|---|
| Separator always `[-–—]?` + `\s*` | Hyphen, en dash, em dash and none all occur |
| `findall`, not `search` | In wrapped forms the first match may be the wrong value |
| `re.I` is not enough for Turkish İ/I | Write `KES[İI]` or search normalised text |
| Decimal `[.,]` | Some offices write levels with a comma |

### 7.3 Typo tolerance and its limits

- Key words of length ≥ 5: edit distance ≤ 1 (`CATI`↔`CAT` via a special list; the general rule stops above 4 letters).
- Tokens of ≤ 3 characters: **zero** tolerance (`KAT` ↔ `CATI`).
- Tolerance only produces **candidates**; acceptance comes from geometry (2.3, Section 8). A "TERRACE PLAN" sheet is a roof sheet if it carries a roof contour and parapet signature; otherwise it is a ground-level terrace.

### 7.4 Negative-neighbour testing (field-measured)

Test every loosening against a **positive** set (must catch) and a **negative** set (must never catch), built from the most dangerous neighbours **sharing the same stem**.

Measured case: the "ROOF PLAN" pattern was loosened for "TERRACE PLAN" and the misspelt "ÇAT PLANI" (one office wrote them so in three files). But "TERRACE FLOOR PLAN" and "SITE PLAN" (*VAZİYET PLANI*) must not count as roofs; without a negative test the loosened pattern swallows them and a 2.6 leak follows.

- A pattern enters production only if it catches **all** positives **and** rejects **all** negatives. Store the test sets with the pattern (Section 10) and rerun them on the next loosening.
- Minimum negative core for the roof pattern: "TERRACE FLOOR PLAN", "SITE PLAN", "ATTIC FLOOR PLAN", "FLOOR PLAN". For sections: detail sheets such as "SECTION DETAIL". Add office-specific neighbours from the field.
- A failing or ambiguous title falls under the 2.6 asymmetric rule (answer side).

---

## 8. Multi-channel reading (the core)

### Rule 1: never read a value from one channel

| Target | Channel A (text) | Channel B (geometry) | Channel C (context) |
|---|---|---|---|
| Section sheet | 7.1 SECTION pattern across all text channels | 2.3 section signatures | Does the plan's section-arrow letter match? |
| Roof contour | roof/terrace in title | A 3.1 contour + slope/ridge **or** parapet signature | Area/bbox agreement with the floor footprint |
| ±0.00 datum | 7.1 LEVEL pattern | Ground-line Y; other levels consistent with it | On the section, at the lowest floor |
| Floor height | Successive level differences | Measured slab-line spacing | Written DIMENSION |
| Door count/size | Opening tags | INSERT count + exploded clusters | One-to-one with wall openings |
| Sheet scale | `1/50` in title | DIMENSION written/measured (6.3) | 6.2 unit inference |

**Matrix trap: section letter ↔ axis (field-measured).** Section spans are an excellent third channel for the plan's building outline (one case matched exactly: section A 8.00, section B 8.60 vs. outline [8.60, 8.00], at 1 mm). But the A/B-to-axis relation is **not fixed**: in the same archive section A was the depth in one project and the width in another. Never assume A↔length, B↔width; try both assignments and keep the smaller deviation, or compare sorted values. The relation is not fixed even within one office.

### Rule 2: agreement levels

```
2+ channels agree AND sources independent → VERIFIED   (enters mm comparison)
2+ channels agree but share a source      → FIDELITY   (NOT verification — see 9.1)
channels contradict                       → CONFLICT   (no automatic choice; report both,
                                                        geometric one marked 'likely')
one channel                               → ESTIMATE   (in the report, not the comparison)
no channel                                → NOT FOUND  (written down, never skipped)
```

### Rule 3: a conflict is a finding

DIM override ≠ measured geometry; INSERT count ≠ tag count; title "TERRACE PLAN" with floor-plan geometry — these are information about the file, not errors:

```
[CONFLICT] door count: INSERT=12, exploded-signature=14, tag=13
           → 2 doors exploded (inside sheet GF-PLAN bbox), 1 tag possibly missing
```

### Rule 4: order channels by cost

Cheap text scan first (candidates), then targeted geometric verification (tests). If text yields nothing, geometry runs alone and the result is at most ESTIMATE — ask the user (Section 10).

### Rule 5: collect in one pass

One `for e in msp` pass builds a type→bucket index and a shared `bbox.Cache` (2.1); the text pool (3.2), counts (3.4) and layer profiles (4.3) all feed from it. On large deliveries this is ~10× faster and removes the temptation to skip a channel.

---

## 9. Metric and experiment discipline

The most expensive field errors were in the **metric**, not the reading. This section is the mandatory filter before any percentage is reported.

### 9.1 Circularity: independence lives in the input, not in the code

Agreement between two channels is not verification; independence must exist in the data **source**. Trace both sides of a metric to the root: `value ← which file ← which sheet ← whose production?`

Measured case: an "input reconciliation" metric compared our floor height with the office's — but ours was an architect parameter read from the office's section, so it compared the office with itself. 11 of 31 projects came from this loop and were reported among "17 agree".

- If the source is shared, don't delete the row — relabel it. It measures **production fidelity** (round-trip consistency), not accuracy. Mandatory report column: `ACCURACY | FIDELITY | OUT-OF-SCOPE`.
- This binds Section 8 Rule 2: agreement is VERIFIED only from independent sources.
- Some parameters may legitimately be read from the answer: the architect's **decisions**, which the plan cannot determine (roof type, floor height, eave, plinth (*subasman*) height). Values **derived** from the plan (wall positions, openings, level chain) must not be — reading them from the answer is self-deception.
- The FIDELITY label **propagates** to every output row derived from the shared source.
- If the parameter is read from the very quantity the output is compared against, the row is not FIDELITY but **TAUTOLOGY**: the metric cannot evaluate that parameter at all.

### 9.2 Instrument or production? Low-score checklist

Work through this before blaming production. (A section comparison showed 1.9%; it was really 100% — the defect was in the metric.)

1. **Constancy:** does "our" side come from the drawing, or a constant/default? A column writing the same value across many projects measures nothing (one case: constant across 21 projects).
2. **Sweep effectiveness:** do threshold changes change the result? Three identical results → suspect the measurement, first the default-argument trap (6.3).
3. **Reader or data:** apply the 2.4 meta rule; a partial match is the signature of missing data.
4. **Scope:** look at failures by hand. The flat roof "without hip or ridge" was correct production and too narrow a metric (4.5): add the signature to the metric, don't blame production.
5. **Label, then report:** each failure gets one class from `{PRODUCTION, METRIC, EXTRACTION, NO-DATA, REFERENCE-INVALID}` (last class: 9.4). Percentages come only after this; a raw percentage misleads.

### 9.3 Choosing thresholds: plateau and panel (field-measured)

No threshold is chosen by intuition; sweep it and find a **plateau**. A clustering threshold of 9.0 m had no justification; swept on a 12-project panel:

| 3 m | 4 m | 5 m | 5.5 m | 6 m | 7 m | 9 m |
|---|---|---|---|---|---|---|
| 4/12 | 6/12 | 8/12 | 8/12 | 8/12 | 7/12 | 7/12 |

The 5–6 m plateau gave the **same** 8 projects; the midpoint 5.5 m was chosen.

- **Drop on both sides.** The 3–4 m drop shows a too-tight threshold fails differently. A one-sided drop means you found a boundary, not an optimum — widen the sweep.
- **Same set, not just same count.** If different groups of 8 pass at two thresholds, the plateau is fake.
- **Panel first, archive second.** Build a 10–15 case panel with both passing and failing cases; test hypotheses in minutes; confirm only the winner on the full archive. (Before this, each hypothesis was a ~1 hour run over 39 projects.)
- Store the winner with its panel result in the calibration file (Section 10).

### 9.4 Physical-impossibility test: non-circular verification (field-measured)

A consequence of 9.1: **two sheets from the same side can test each other.** The office's roof sheet and section sheet draw the same building; the physical necessity between them is a test that never looks at our production, so it is not circular.

On a denominator of 9 (projects where the office's roof contour and both sections were readable), **3 failed**:

| Project | Office roof contour | Office's own section span |
|---|---|---|
| Project A | 5.85 m | 6.60 m |
| Project B | 3.80 m | 6.63 m |
| Project C | 6.25 m | 10.05 m |

A roof cannot be smaller than the building (a hipped eave projects outward; a flat-roof parapet is at most equal). All three had been counted as **our** production defects.

> The reference is tested too. When a physical necessity links two values from separate reference sheets — roof ≥ building; floor height > door height; window width ≤ wall length; building ≥ largest room — it is a test. A reference that fails gets `REFERENCE-INVALID` (part of the 9.2 class set), not "our error".

**Test each direction separately; one-directional is legitimate (field-measured).** Making it two-directional ("the roof also cannot exceed building + plausible eave") was wrong: a partially read section understates the building, so the upper bound is unsound. That metric wrongly rejected three projects (section ↔ roof: 5.31 ↔ 22.77, 9.53 ↔ 19.62, 10.75 ↔ 12.61). The lower direction is sound: a partial section shows the building smaller, so a roof smaller still is a real contradiction.

> Before building a test in two directions, write down each direction's assumption. If incomplete reading breaks one, drop that direction. A one-directional test is not incomplete; it is honest.

Missing-data thresholds (e.g. "partial section") are **ratios** of the compared quantity, not absolutes, and are swept with the plateau method.

---

## 10. Recording what was learned

Every discovered variant and calibrated threshold should be recognised for free next time. Three knowledge files:

```jsonc
// layer-mappings.json — POSITIVE and NEGATIVE matches together
{"mappings": [
  {"pattern": "CATI|CAT\\b|TERAS.*PLAN", "component": "roof",
   "confidence": "high", "seen_in": ["projectA"]},
  {"pattern": "S-MAHYA", "component": "water_tank",     // anti-example: NOT a ridge
   "not_component": "roof", "confidence": "high", "seen_in": ["projectC"]}
]}

// variants.json — encoding variants + pattern TEST SETS (7.4)
{"level_formats": ["±0.00", "±0.00 (G.K.:+100.00)"],
 "section_titles": ["A-A KESİTİ", "AA KESİTİ"],
 "contour_encoding": {"projectB": "LINE chain, gap≈3mm"},
 "pattern_tests": {"ROOF": {"positive": ["ÇATI PLANI", "ÇAT PLANI", "TERAS PLANI"],
                            "negative": ["TERAS KAT PLANI", "KAT PLANI"]}}}

// calibration.json — office-specific NUMERIC thresholds
{"officeX": {"gap_tol": 3.0, "similarity_threshold": 0.82, "has_frame": true,
             "title_position": "bottom_strip", "unit": "cm",
             "sheet_margin": 0.4, "set_layout": "architectural+formwork+plumbing"}}
```

**Thresholds are parameters.** The 5.0 / 0.8 / 2×h values here are starting assumptions. Turn a hand-verified archive subset (sheets with known contours, files with known sections, known swallow/cut cases) into a **regression set**; test each threshold change by catch rate and false-match rate, passing parameters in the call (6.3) and choosing by plateau-and-panel (9.3); write the winner under the office's name.

Unknown variant flow: ask the user with a reasoned guess ("Layer `Ş-mahya` has a circle and a volume text — water tank?") → on confirmation record it with `seen_in` → recognise it next time without asking. Nothing is written as `confidence: high` without confirmation. Negative matches and negative test sets are as valuable as positives. Also record metric rows labelled FIDELITY, so the same loop is not repeated.

---

## 11. Exit checklist

- [ ] Hygiene pass ran: duplicate, zero-length, DEFPOINTS, off-layer and outlier reports (1.2)
- [ ] Coordinates in WCS; extrusion ≠ (0,0,1) transformed; Z spread checked (1.1)
- [ ] Sheets separated; every value carries a sheet id (2)
- [ ] Every cell passed edge-margin and size-plausibility; cut/swallow suspects flagged (2.4)
- [ ] Duplicate sets found by fingerprint; floor count from title variety, not cell count (2.5)
- [ ] Input title list passed the answer-stem scan; ambiguous sheets on the answer side (2.6)
- [ ] Every value labelled VERIFIED / FIDELITY / CONFLICT / ESTIMATE / NOT FOUND (8); only VERIFIED entered mm comparison
- [ ] Contour search tried all seven encodings, visible in the log, after step 0 (3.1)
- [ ] Text search walked all seven channels (3.2)
- [ ] No layer eliminated by prefix; content/name contradictions flagged (4)
- [ ] INSERTs opened recursively; raw vs opened inventories compared; XREF/PROXY reported (5)
- [ ] Unit confirmed by two independent elements; scale per sheet (6)
- [ ] Every production pattern passed positive + negative tests; sets stored (7.4)
- [ ] Metric rows traced for source independence; ACCURACY/FIDELITY split reported (9.1)
- [ ] Low scores went through 9.2 before being called production errors; failures classed {PRODUCTION, METRIC, EXTRACTION, NO-DATA, REFERENCE-INVALID}
- [ ] Thresholds from a plateau-and-panel sweep; panel has passing and failing cases; plateau has drops on both sides and a stable case set (9.3)
- [ ] References passed physical-impossibility tests; failures are REFERENCE-INVALID; each direction written with its assumption (9.4)
- [ ] Small contours checked by cell-to-contour ratio; CUT only when content fills the cell (2.4)
- [ ] Normalised layer candidates not merged; each tested separately (3.1)
- [ ] Output DXF unit stamp derived from input and plausibility-tested after writing (6.1)
- [ ] Eliminated ratio reported after layer filtering; large eliminations warned (4.2)
- [ ] New variants, test sets and calibrated thresholds recorded (10)
