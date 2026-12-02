# Worked example: a fictional two-storey house

> **Fictional.** This house was designed for this repository. It is not derived from any real project, client or site.

A draft plan drafted the way real office drafts arrive, not the clean way a generator would write it:

- the whole sheet is rotated **0.4°**
- **millimetre** units
- office-style layer names (`Duv_dis`, `Duv_ic`, `betonarme`, `Doğrama`, `pafta`) that the reader **does not use**
- **σ = 0.1 mm** noise on every vertex
- both storeys side by side on one sheet, with their relative position written nowhere

```bash
python -m examples.kurgu_ev.tasarim          # writes taslak.dxf from the design in tasarim.py
archplan run examples/kurgu_ev/taslak.dxf --out examples/kurgu_ev/cikti \
         --storey-height 3.0 --plinth 0.45 --roof-pitch 33 --eaves 0.6 --sill 0.9
```

The flags are the architect's **declarations**: storey height, plinth, roof pitch, eaves and sill height. A plan
does not state them, so they are declared, never read from a finished drawing.

## Input: the draft plan

![draft plan](png/taslak.png)

## What was read, against the design

| | Ground floor (design / read) | Upper floor (design / read) |
|---|---|---|
| Walls (outer + partitions) | 10 / 10 | 9 / 9 |
| Columns | 6 / 6 | 6 / 6 |
| Doors + windows | 12 / 12 | 11 / 11 |
| Rooms (by name) | ANTRE, SALON, MUTFAK, ÇALIŞMA, MERDİVEN ✓ | HOL, YATAK ODASI 1–3, BANYO ✓ |
| Storey alignment | reference | from **6 columns** stacked within 1 mm (no question) |
| Geometry | walls and columns within **1 mm** of the design | within **1 mm** |

The reader raised **no questions**: units, storeys, alignment, door/window sizes and sills were all resolved.
The model raises **one**. The one-storey entrance projects beyond the upper floor, and the pipeline models its roof as a flat
terrace and *asks* whether that is right, instead of deciding silently (`cikti/QUESTIONS.md`).

These checks run in CI: `tests/test_kurgu_ev.py`.

## Output: drawings generated from the model

| Section A-A, cut through the entrance doors | Front elevation |
|---|---|
| ![section](png/10_section_A-A.png) | ![elevation](png/20_elevation_on.png) |
| **Roof plan:** hipped roof, flat terrace over the entrance | **Section B-B** |
| ![roof plan](png/30_roof_plan.png) | ![section B](png/10_section_B-B.png) |

All four elevations, both sections, the roof plan (DXF), a door/window schedule and room area table (CSV + DXF) and
an IFC 4.3 model are in `cikti/`. Sections and elevations carry storey, overall height and width dimensions; all 33
are re-measured from the drawn geometry by the dimension audit (PASS, max 0.1 mm).

## Independent audit

Both sections were compared with the **raw draft file**, never with the model: `section A PASS (max 0.16 mm)`, `section B PASS (max 0.19 mm)`
(`cikti/AUDIT.json`). The openings on all four facades are checked the same way: front, rear, right and left
**PASS** (max 0.22, 0.32, 0.42, 0.28 mm). The roof plan's eaves outline against the raw top storey offset by the
declared 0.6 m eaves: **PASS** (max 0.33 mm).

This example also exposed a weakness in the audit itself. Section A crosses the entrance doors. Cutting a noisy door
rectangle out of its wall left 0.1 mm slivers, the audit counted them as walls and anchored its offset on one of
them, and it reported a 10 m error. Slivers below 10 mm are now dropped. The offset is chosen from the candidate that
matches the most intervals over all storeys, and the 12 audit mutation tests still fail as they should.

## 3D

| | |
|---|---|
| ![house](../../docs/img/house_3d.jpg) | ![ground floor from above](../../docs/img/house_ground_floor_3d.jpg) |

Open it in the [live viewer](https://bahadirkilic1925.github.io/archplan-core/viewer/?m=kurgu-ev.json).
