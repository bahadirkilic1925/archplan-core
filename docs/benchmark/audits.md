# Audit benchmark: do the independent audits read every wall drafting style?

    python -m dogrula.denetim_benchmark --n 30 --seed 7 --out docs/benchmark

A long row can run in slices (`--rows messy --cases 0 10`, then `10 20`, `20 30`); every case is still drawn and
perturbed, so the cases are the same as in a full run. The current table was run that way.

Each case: a random synthetic building → DXF → perturbation (same rows as the main benchmark) → the **full chain**
(reader, model, sections, elevations, roof plan) → the four independent audits, which read the raw draft and the
generated files, never the model. A case counts per channel. Raw results: `audits.json`.

A FAIL means one of two things, and every one below is triaged: the audit caught a real error of the pipeline, or the
audit itself misread the draft (an instrument defect).

## Seed 7, n = 30 per row

After the audit fixes of V8 (current), after the reader fixes R1d and R1e, after V7 alone, and before V7:

| row | section | elevation | roof plan | dimensions | after R1d/R1e: elevation / roof | after V7 only: section / elevation / roof | before V7 |
|---|---|---|---|---|---|---|---|
| `none` | 30 / 30 | 30 / 30 | 30 / 30 | 30 / 30 | 30 / 30 | 30 / 30 / 30 | 29 / 29 / 29 |
| `line_pairs` | 30 / 30 | 30 / 30 | 30 / 30 | 30 / 30 | 30 / 30 | 28 / 29 / 30 | 13 / **0** / 13 |
| `broken_walls` | 30 / 30 | 30 / 30 | 30 / 30 | 30 / 30 | 30 / 30 | 30 / 30 / 30 | 30 / **0** / 24 |
| `clutter` | 30 / 30 | 30 / 30 | 30 / 30 | 30 / 30 | 30 / 30 | 29 / 30 / 30 | 28 / 29 / 29 |
| `messy` | 30 / 30 | 30 / 30 | 30 / 30 | 30 / 30 | 29 / 26 | 28 / 28 / 25 of 29 | 24 / 12 / 20 |

On the development seed 11 (same n), V8 took `messy` elevation 27 → 30 / 30 and roof 26 → 30 / 30; every other row
is 30 / 30 on every channel with the V8 audit.

After V7 alone, `messy` had 29 audited cases: case 14 crashed in section generation. Dimensions did not change; that
audit reads only the generated files.

Before V7 the audits read only closed polygons. On loose line walls they saw no walls at all. The `line_pairs` section
passes before V7 were luck: in the dev cases inspected, the cut line crossed windows, and a window rectangle is as wide
as its wall.

## Triage of every FAIL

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
  the crash returns, with the R1d fix reverted it does not. *Root cause (G4):* the false flight's first and last
  lines ran opposite ways, so its well was a bowtie; the detector now orients riser lines, and an invalid base is a
  question. With the R1e rule disabled again the case no longer crashes.

**Instrument defects (the audit was wrong), fixed in V8:**

- `messy` cases 9, 15 and 19: the roof plan's eaves 8.5–20.9 mm off. A noise zigzag at one reflex corner became a
  chamfer in the audit's own outline; the generated roof plan has the true corner (item 6 below).
- `messy` case 20: roof plan 4.9 mm off and right facade openings 5 mm off. A wall stub outside the audit's wall rule
  moved the origin of every storey (item 7 below). Seed 11 cases 4 and 13 were the same, with the stub drawn with a
  fifth vertex on one edge.

## What the audits share with the reader

ADR 0004 asks the audit not to reuse the reader's rules. On loose-line and cut walls it still shares one convention
with it: an opening is a rectangle (or a door gap) whose width a nearby tag states within 5 mm, tags read as
`K1(90/210)` or `K1 90/210` in cm with K, P or F as the type, walls at most 600 mm thick. A wrong width in one tag is
caught (the reader raises a CONFLICT and uses the drawn width; the audit does not find the opening and fails the
elevation). A wrong convention for a whole office is not. On closed-polygon walls the audit finds the opening
without a tag, but uses the nearest tag to tell a door (K) from a window and to keep untagged rectangles off the
facade.

That a shared convention cannot check itself was not hypothetical: until 6 Dec 2026 both channels read only
`K1 90/210`, the form the synthetic drafts write, while 1,040 of 1,093 typed tags on 24 real drafts are written
`K3(100/210)` ([tags on real drafts](tags-real-drafts.md)). Every audit passed on synthetic drafts throughout. One
test table now pins the grammar for the reader and both audit modules (`tests/test_dograma_etiketi.py`).

A second shared convention is the model's origin: the bounding box of the ground floor's **walls**. The audit finds
walls with its own rule (elongated rectangles), and since V8 it also counts a compact rectangle that is not square
and is as thick as the walls (within 5 mm) as a wall stub. The reader classifies such a stub the same way. A square
compact rectangle is a column on both sides.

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

6. **Noise at reflex corners (V8).** 0.1 mm noise leaves sub-millimetre zigzags where the outline turns inward. The
   mitre buffer of the roof-plan audit's outline closing turned such a zigzag into a 90 mm chamfer, so the expected
   eaves were 8–21 mm off a roof plan that was right (checked against the raw corner). The outline is now simplified
   by 0.2 mm (twice the noise) before closing.
7. **Wall stubs and the origin (V8).** A 550 × 250 mm stub on the ground floor (aspect 2.2) failed the audit's
   elongated-wall rule. On a rotated drawing the walls' bounding box then lost its lowest corner and every storey
   moved 4.8 mm: roof plan and side elevation 4.9 mm off. See the shared convention above.

Items 1 and 2 were in the audit before V7. They were hidden in the published examples because no example has a long
wall with three windows or a column as thick as its wall.
