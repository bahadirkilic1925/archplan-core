# Worked example: an adapted four-storey house

> **Adapted, used with permission.** The ground floor is adapted from a real architect's design, and the architect
> agreed to this use. It was **modified**: mirrored, stretched by 600 mm and 900 mm, one gap in the envelope closed
> and three partition pieces completed. The three upper floors are typical floors derived from it; the source had two
> storeys. No site, title block, names or dates were kept. **This is not an existing building.**

The [fictional house](../kurgu_ev/) was drawn for this repository. This one keeps a real draft's habits, which tested the
reader in ways the generator had not:

- **rectangular 30×60 columns** between 20 cm walls (aspect 2.0–2.2), next to 20×32 wall stubs
- partitions of two thicknesses, 10 and 20 cm
- full-width 160 cm openings that take up a whole wall run between two columns
- a section line running nearly parallel to a column face, because the sheet is rotated

The draft is written with the same defects as the fictional house: rotated **−0.7°**, millimetres, office layer names
(`Duvar`, `Kolon-Betonarme`, `doğrama`) that the reader does not use, and σ = 0.1 mm vertex noise.

```bash
python -m examples.turev_ev.tasarim
archplan run examples/turev_ev/taslak.dxf --out examples/turev_ev/cikti \
         --storey-height 3.0 --plinth 0.6 --roof-pitch 30 --eaves 0.5 --sill 0.9
```

## Input: the draft plan (four storeys on one sheet)

![draft plan](png/taslak.png)

## Result

| | each of the 4 storeys (design / read) |
|---|---|
| Walls | 15 / 15 |
| Columns (30×55 to 30×65) | 9 / 9 |
| Doors + windows | 11 / 11, all widths from tag + drawing in agreement |
| Rooms | 6 / 6, each closed and named |
| Storey alignment | from stacked columns (no question) |
| Open questions | **0** |
| Independent audit | section A **PASS** (max 0.21 mm) · section B **PASS** (max 0.28 mm) |
| Elevation audit | openings on all four facades vs the raw plan: **PASS** (max 0.35 mm; the right facade has no openings, so it tests nothing) |
| Roof-plan audit | eaves outline vs the raw top storey + declared 0.5 m eaves: **PASS** (max 0.44 mm) |
| Dimension audit | **PASS**, 46 dimensions in 2 sections and 4 elevations (max 0.2 mm) |
| Schedules | 11 door/window types, 44 openings, equal to the design; 24 rooms, net 286.76 m², gross 327.52 m² |
| IFC 4.3 | 0 validation errors |

Checked in CI: `tests/test_turev_ev.py`.

| Section B-B | Front elevation | Roof plan |
|---|---|---|
| ![section](png/10_section_B-B.png) | ![elevation](png/20_elevation_on.png) | ![roof](png/30_roof_plan.png) |

## What this example found

It was not green on the first run. Each problem below is now a commit with a test:

1. **Reader: rectangular columns.** A column was "compact, aspect < 2". 30×60 columns (aspect 2.0–2.2) fell through as
   unclassified, and a 20×32 wall stub became a column. Now, a non-square compact rectangle whose short side equals one of
   the drawing's wall thicknesses (within 5 mm) is a wall stub; otherwise it is a column. Before: 6/9, 7/9, 5/9 columns
   per storey, 12 polygons unclassified. After: 9/9 on every storey, 0 unclassified.
2. **Section generator: sliver walls.** Cutting a door out of a wall left a 0.1 mm strip where the door was drawn
   0.1 mm narrower than its wall. The cut wall was then drawn as one full-height C shape across the doorway. The
   independent audit flagged it (4.5 m off) and the generator now drops strips thinner than 1 mm.
3. **Section lines in the building's axes.** Lines were drawn in the sheet's x/y axes. On a rotated sheet, a line can
   run nearly parallel to a column face and turn a 0.3 mm face difference into 23 mm along the line. Lines now follow the
   building's dominant wall direction, the way an architect draws them.
4. **Audit instrument, twice.** The audit took its origin from the bounding box of all polygons, while the model's
   origin convention is the walls. A corner column sticking 7 mm out of a rotated wall made those disagree (243 mm along
   the line). Its own column rule also only knew square columns, so it fell back from column anchors to envelope centres
   (5.8 mm). Both rules were fixed in the audit's own code, independently of the reader, and the 12 mutation tests still fail when they should.

Once fix 1 was in, the model matched the raw drawing within 0.44 mm on every element. The remaining failures were in
the drawings derived from it or in the instrument that checks them. Measuring the model against the raw file
separately is what told those apart: a high audit number by itself does not say which side is wrong.
