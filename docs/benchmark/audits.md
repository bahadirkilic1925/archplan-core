# Audit benchmark: do the independent audits read every wall drafting style?

    python -m dogrula.denetim_benchmark --n 30 --seed 7 --out docs/benchmark

Each case: a random synthetic building → DXF → perturbation (same rows as the main benchmark) → the **full chain**
(reader, model, sections, elevations, roof plan) → the four independent audits, which read the raw draft and the
generated files, never the model. A case counts per channel. Raw results: `audits.json`.

A FAIL means one of two things, and every one below is triaged: the audit caught a real error of the pipeline, or the
audit itself misread the draft (an instrument defect).

## Seed 7, n = 30 per row

After the reader fixes R1d and R1e (current), after V7 alone, and before V7:

| row | section | elevation | roof plan | dimensions | after V7 only: section / elevation / roof | before V7 |
|---|---|---|---|---|---|---|
| `none` | 30 / 30 | 30 / 30 | 30 / 30 | 30 / 30 | 30 / 30 / 30 | 29 / 29 / 29 |
| `line_pairs` | 30 / 30 | 30 / 30 | 30 / 30 | 30 / 30 | 28 / 29 / 30 | 13 / **0** / 13 |
| `broken_walls` | 30 / 30 | 30 / 30 | 30 / 30 | 30 / 30 | 30 / 30 / 30 | 30 / **0** / 24 |
| `clutter` | 30 / 30 | 30 / 30 | 30 / 30 | 30 / 30 | 29 / 30 / 30 | 28 / 29 / 29 |
| `messy` | 30 / 30 | 29 / 30 | 26 / 30 | 30 / 30 | 28 / 28 / 25 of 29 | 24 / 12 / 20 |

After V7 alone, `messy` had 29 audited cases: case 14 crashed in section generation. Dimensions did not change; that
audit reads only the generated files.

Before V7 the audits read only closed polygons. On loose line walls they saw no walls at all. The `line_pairs` section
passes before V7 were luck: in the dev cases inspected, the cut line crossed windows, and a window rectangle is as wide
as its wall.

## Triage of every remaining FAIL

**Caught pipeline errors (the audit is right), all fixed since:**

- `line_pairs` cases 11 and 26, T plans: the reader **invents a wall** that closes the T junction. Section A shows a
  wall the raw plan does not have (case 11 also on the right facade). The main benchmark scored these as passes until
  its comparison was fixed the same day ([README](README.md), second change): `line_pairs` 300 → 292 / 300.
  *Fixed (R1d):* the reader checked the short side of the paired rectangle, not the distance between the lines;
  the two end lines across the junction passed as a wall. Both cases pass now.
- `clutter` case 7 and `messy` case 10: the reader **invents a stair** from structural grid lines (a 52 × 20 m "flight"
  marked DOGRULANDI on the top storey). The section draws its outline; the plan has no riser lines. The main benchmark
  does not compare stairs. *Fixed (R1e):* a run whose rectangle holds a closed polygon is not a flight. Both pass.
- `messy` case 14: **crash in section generation** (`GEOSException` in `kesit()`, an invalid prism in the model). The
  main benchmark does not run generation. *Cause, by bisection:* the false stair of R1e; with the R1e rule disabled
  the crash returns, with the R1d fix reverted it does not.

**Not yet triaged:**

- `messy` cases 9, 15, 19 and 20 (unchanged by the reader fixes): the roof plan's eaves are 4.9–20.9 mm off the raw top-storey outline, in all three
  wall styles. Case 20 also has facade openings 5 mm off. Every case has 0.5° rotation and 0.1 mm noise together.
  Unknown whether the reader or the audit's outline rules (closing, opening, Douglas-Peucker 30 mm) are wrong.

## What the audits share with the reader

ADR 0004 asks the audit not to reuse the reader's rules. On loose-line and cut walls it still shares one convention
with it: an opening is a rectangle (or a door gap) whose width a nearby tag states within 5 mm, tags read as
`K1 90/210` in cm, walls at most 600 mm thick. A wrong width in one tag is caught (the reader raises a CONFLICT and
uses the drawn width; the audit does not find the opening and fails the elevation). A wrong convention for a whole
office is not. On closed-polygon walls the audit's opening rule uses no tag.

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
