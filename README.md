# archplan-core

**Draft floor-plan DXF → verified building model → sections, elevations, roof plan (DXF) and IFC.**

A geometry-first pipeline for architectural drawing production. It reads an architect's draft plan,
builds a 3D building model in which every field carries its *source* and *confidence*, and derives the
drawing set from that model only. When the drawing does not say something, the pipeline asks instead of guessing.

| Draft plan (input) | Section A-A (output) |
|---|---|
| ![plan](docs/img/plan.png) | ![section](docs/img/section.png) |
| **Front elevation (output)** | **Roof plan (output)** |
| ![elevation](docs/img/elevation.png) | ![roof plan](docs/img/roof_plan.png) |

*All images are produced by `python demo.py` from a synthetic plan. No real project data ships with this repository.*

## Quick start

```bash
pip install -e .[dev]
python demo.py --sekil T --katlar 2 --out out     # shapes: dikdortgen | L | T | U
pytest                                            # 133 tests
```

`out/` then holds the draft plan, two sections, four elevations, the roof plan, an IFC 4.3 model,
`model.json` and `QUESTIONS.md`, the open questions the pipeline could not answer from the drawing.

## Pipeline

```
draft DXF ──► algi/okuma   geometry-first reader          (DXF → reader dictionary + questions)
          ──► algi/a1      adaptor + structure            (→ building model: walls, columns, openings,
                                                              rooms, slabs, beams, roof)
          ──► bina/        model schema, invariants, geometry kernels, IFC export
          ──► turet/       sections · elevations · roof plan (from the model only, never from DXF)
          ──► dogrula/     synthetic generator, metamorphic tests, round-trip checks
```

## Design principles

1. **Geometry decides, names only hint.** Entities are classified by shape, not by layer name.
   Walls are elongated bodies, openings lie inside walls, columns are compact and sheet frames contain walls in two
   directions. The drawing unit is inferred from wall thickness and cross-checked with `$INSUNITS`.
   Test: moving every entity to layer `0` gives an identical model.
2. **No silent choices.** Anything the drawing does not state is returned as a question and never filled in
   with a made-up value. That covers window sill height, storey alignment and two room names inside one
   closed region. Provisional values are marked `GEÇİCİ` (provisional) and stay visible.
3. **Provenance on every field.** Model elements carry `kaynak` (source: drawn / declared / inferred /
   synthetic …) and `guven` (confidence: VERIFIED / ESTIMATE / CONFLICT). Lengths declare which face they
   measure (`kaba_yapi` structural vs `sivali` plastered).
4. **Architect decisions are declared, not reverse-engineered.** Storey height, roof pitch, eaves width and
   sill height come from a project declaration. A default from `kurallar/` enters as an estimate *with* a
   question.
5. **Thresholds live in data, not code.** Every tolerance is read from `kurallar/*.yaml`. The drawing style
   (layers, pens, text sizes) is a swappable catalog (`turet/stil/katalog.yaml`, neutral AIA-like here).
6. **Measured at 1 mm.** Verification compares against independently generated truth, never against the
   pipeline's own output.

## What is verified

| Check | Where |
|---|---|
| Round trip synthetic model → DXF → reader → model at **1 mm** (wall bodies, columns, door/window footprints, heights and sill levels, net room boundaries), 4 plan shapes × setbacks × cm/mm drawings | `tests/test_dxf_okuyucu.py` |
| Same model when all layer names are erased | `tests/test_dxf_okuyucu.py` |
| Unknowns come back as questions, declared values close them | `tests/test_dxf_okuyucu.py` |
| Metamorphic: translating or rotating the building moves every output by exactly that transform (Hypothesis) | `tests/test_metamorfik.py` |
| Straight-skeleton roof: planar faces, ridge / hip / valley counts for T, L, U plans | `tests/test_iskelet.py` |
| Model invariants (storey stacking, openings inside walls, outline closure) | `tests/test_degismez*.py` |
| Sections, elevations, roof plan: cut / beyond / far pens, hidden openings, roof profile and silhouette | `tests/test_kesit*.py`, `test_gorunus.py`, `test_cati_plani.py` |
| IFC 4.3 export validates with zero errors | `tests/test_ifc.py` |

Two defects this suite found while the repository was being assembled:

- **The synthetic generator had a defect.** At re-entrant corners of T and U plans two wall bodies touched at a
  single point, so the room never closed. The reader now treats walls *plus columns* as the enclosing body,
  which is architecturally correct anyway.
- **"Net room" was a definition gap, not a reader bug.** The generator's rooms ignored the corners of
  columns that stick out of the walls. The test's truth is now derived from the generator's own columns,
  never from the reader's output, so the test was not bent to fit the code.

## Lessons from real drawings (anonymised)

This core was split out of a private product that runs on real architectural drafts. Several rules in the
code record measurements made there. For example:

- Drafts are often rotated 0.4–0.6°. An axis-parallel elevation then drifts about 90 mm over 12 m, so
  elevations are taken parallel to the building's own axis.
- An outline simplification tolerance of 15 mm leaves plaster steps (41 corners). 30 mm gives the true outline.
  60 mm swallows a real corner. 30 was chosen from the plateau, not by fit.
- Reading the opening direction from the drawing's own vector was about 1° off, which pushed 26 openings
  partly outside their walls. Openings are now projected onto the host wall's axis.

**Open problem, stated plainly.** In the private product the full pipeline agrees with the panel projects it was
developed against, but it does **not** yet generalise across the whole drawing archive. Drafts are drawn in
many different ways. Closing that gap without overfitting to the panel is the current work, using held-out
projects, metamorphic tests and the measure-first rules above.

## Known limitations of this release

- The reader handles closed-polygon walls, columns and openings, plus TEXT/MTEXT. Line-pair walls, blocks,
  hatches and dimension entities are not read yet.
- Storey alignment uses the centre of the wall envelope and asks a question. Column-anchored alignment is next.
- Interior rooms come only from enclosed regions. A region holding two room names is reported, not split.
- No stairs, foundations, dimensions or sheet packaging in this release.

## Roadmap

- [ ] Line-pair wall reader (two parallel lines → wall body) with gap closing at openings
- [ ] Block and attribute reading for doors and windows
- [ ] Column-anchored storey alignment
- [ ] Public-dataset benchmark (license-compatible CAD floor plans)
- [ ] Stair sections from plan projection

## Repository layout

| Path | Contents |
|---|---|
| `algi/okuma/` | standalone geometry-first DXF reader |
| `algi/a1/` | reader dictionary → model; outline, structure (slabs, beams, roof), sheet-leak repair |
| `bina/` | model schema (pydantic), invariants, geometry (polygons, prisms, straight skeleton), IFC export |
| `turet/` | section, elevation and roof-plan generators; DXF writer; style catalog |
| `dogrula/` | synthetic building generator and DXF writer, metamorphic checks |
| `olcut/` | measurement contract schema: every score line has a denominator, a label and a threshold source |
| `kurallar/` | tolerances and structural defaults (data, not code) |

Identifiers are Turkish, since the product serves Turkish practices. A short glossary: *bina* building ·
*kat* storey · *duvar* wall · *kolon* column · *boşluk* opening · *kapı/pencere* door/window ·
*mahal* room · *çatı* roof · *kesit* section · *görünüş* elevation · *soru* question ·
*kaynak/güven* source/confidence · *beyan* declaration.

## License

TBD.
