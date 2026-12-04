# Audit benchmark: do the independent audits read every wall drafting style?

    python -m dogrula.denetim_benchmark --n 30 --seed 7 --out docs/benchmark

Each case: a random synthetic building → DXF → perturbation (same rows as the main benchmark) → the **full chain**
(reader, model, sections, elevations, roof plan) → the four independent audits, which read the raw draft and the
generated files, never the model. A case counts per channel. Raw results: `audits.json`.

A FAIL means one of two things, and every one below is triaged: the audit caught a real error of the pipeline, or the
audit itself misread the draft (an instrument defect).

## Seed 7, n = 30 per row, before and after V7

| row | section | elevation | roof plan | dimensions | before V7: section / elevation / roof |
|---|---|---|---|---|---|
| `none` | 30 / 30 | 30 / 30 | 30 / 30 | 30 / 30 | 29 / 29 / 29 |
| `line_pairs` | 28 / 30 | 29 / 30 | 30 / 30 | 30 / 30 | 13 / **0** / 13 |
| `broken_walls` | 30 / 30 | 30 / 30 | 30 / 30 | 30 / 30 | 30 / **0** / 24 |
| `clutter` | 29 / 30 | 30 / 30 | 30 / 30 | 30 / 30 | 28 / 29 / 29 |
| `messy` | 28 / 29 | 28 / 29 | 25 / 29 | 29 / 29 | 24 / 12 / 20 |

`messy` has 29 audited cases: one case crashes in section generation before any audit runs (below).
Dimensions did not change; that audit reads only the generated files.

Before V7 the audits read only closed polygons. On loose line walls they saw no walls at all. The `line_pairs` section
passes before V7 were luck: in the dev cases inspected, the cut line crossed windows, and a window rectangle is as wide
as its wall.

## Triage of every remaining FAIL

**Caught pipeline errors (the audit is right):**

- `line_pairs` cases 11 and 26, T plans: the reader **invents a wall** that closes the T junction. Section A shows a
  wall the raw plan does not have (case 11 also on the right facade). The main benchmark scored these as passes until
  its comparison was fixed the same day ([README](README.md), second change): `line_pairs` 300 → 292 / 300.
- `clutter` case 7 and `messy` case 10: the reader **invents a stair** from structural grid lines (a 52 × 20 m "flight"
  marked DOGRULANDI on the top storey). The section draws its outline; the plan has no riser lines. The main benchmark
  does not compare stairs.
- `messy` case 14: **crash in section generation** (`GEOSException` in `kesit()`, an invalid prism in the model). The
  main benchmark does not run generation.

**Not yet triaged:**

- `messy` cases 9, 15, 19 and 20: the roof plan's eaves are 4.9–20.9 mm off the raw top-storey outline, in all three
  wall styles. Case 20 also has facade openings 5 mm off. Every case has 0.5° rotation and 0.1 mm noise together.
  Unknown whether the reader or the audit's outline rules (closing, opening, Douglas-Peucker 30 mm) are wrong.

## Instrument defects found and fixed while building this table

1. **Floor frames.** "A polygon that contains ≥ 3 polygons" also matched a long outer wall with three windows in it,
   so 4-storey T/U plans read as 16–20 storeys. Frame contents must now lie strictly inside (`contains_properly`); a
   window shares the faces of its wall. 3 of 30 clean dev cases.
2. **Square columns as openings.** A column as thick as its wall lies wholly inside the corner's wall rectangles, and
   a door or window tag was nearby. An opening now has to run along its wall (long side ≥ 1.2 × depth). 3 of 30 clean
   dev cases.
3. **One tag, one opening.** In a cut wall, a wall piece as long as the window next to it passes every other test. A
   tag now goes to the nearest candidate only.
4. **Door gap on noise.** "The gap is empty" was an absolute 1 mm², but 0.1 mm of jamb noise alone overlaps about
   20 mm². It is now relative (≤ 10 % of the gap).
5. **Exact noding (tried, dropped).** Lines were snapped, noded and polygonized. Each of three GEOS behaviours lost a
   wall piece on noisy drafts:
   - snap moves an end onto a vertex, never onto the middle of an edge;
   - overshoots ran along flush column faces;
   - `polygonize` silently drops rings that touch themselves.

   The audit now reads regions between the **ink** (every line widened by 1 mm). This closes gaps up to 2 mm without
   any topology. Solid regions are grown back with mitre corners, which is exact for rectangles.

Items 1 and 2 were in the audit before V7. They were hidden in the published examples because no example has a long
wall with three windows or a column as thick as its wall.
