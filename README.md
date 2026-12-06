# archplan-core

[![tests](https://github.com/bahadirkilic1925/archplan-core/actions/workflows/tests.yml/badge.svg)](https://github.com/bahadirkilic1925/archplan-core/actions/workflows/tests.yml)
[![coverage 92%](https://img.shields.io/badge/coverage-92%25-2e9d5b.svg)](.github/workflows/tests.yml)
[![typed: mypy](https://img.shields.io/badge/typed-mypy-2a6db2.svg)](pyproject.toml)
[![lint: ruff](https://img.shields.io/badge/lint-ruff-d7ff64.svg)](pyproject.toml)
[![license: AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-blue.svg)](LICENSE)
[![3D viewer](https://img.shields.io/badge/3D%20viewer-live-2e9d5b.svg)](https://bahadirkilic1925.github.io/archplan-core/viewer/)

**Draft floor-plan DXF → verified building model → sections, elevations, roof plan (DXF) and IFC.**

A geometry-first pipeline for architectural drawing production. It reads an architect's draft plan,
builds a 3D building model in which every field carries its *source* and *confidence*, and derives the
drawing set from that model only. When the drawing does not say something, the pipeline asks instead of guessing.

![From a draft plan DXF to sections, elevations, roof plan and a 3D model coloured by confidence](docs/img/demo.gif)

### Worked example: a fictional two-storey house

Drafted the way office drafts arrive: rotated 0.4°, millimetre units, office layer names, vertex noise.
The draft is read with **no questions**, matches the design at 1 mm, and the generated sections pass the
independent audit, including a section along the stair whose risers are checked against the plan's riser lines.
[Full walkthrough →](examples/kurgu_ev/)

| Draft plan (input) | Section A-A (output) |
|---|---|
| ![plan](examples/kurgu_ev/png/taslak.png) | ![section](examples/kurgu_ev/png/10_section_A-A.png) |
| **Front elevation (output)** | **Roof plan (output)** |
| ![elevation](examples/kurgu_ev/png/20_elevation_on.png) | ![roof plan](examples/kurgu_ev/png/30_roof_plan.png) |
| **3D model** | **Ground floor from above** |
| ![house 3D](docs/img/house_3d.jpg) | ![ground floor](docs/img/house_ground_floor_3d.jpg) |

### Worked example: an adapted four-storey house

The ground floor of a real architect's design, used with permission and **modified** (mirrored, stretched,
storeys added; not an existing building). It keeps a real draft's habits: 30×60 columns, wall stubs, two partition
thicknesses. All 4 storeys are read as designed with **0 questions** and both sections pass the audit. It was not
green on the first run; [what it found →](examples/turev_ev/)

| Draft (4 storeys on one sheet) | Section B-B | Front elevation |
|---|---|---|
| ![plan](examples/turev_ev/png/taslak.png) | ![section](examples/turev_ev/png/10_section_B-B.png) | ![elevation](examples/turev_ev/png/20_elevation_on.png) |

*The two-storey house is fictional and was designed for this repository; the four-storey house is adapted with permission as described. All images are produced by the pipeline. No real project data ships with this repository.*

![3D viewer coloured by confidence: walls, windows and roof verified (green); slab and beam thickness are rule defaults, so they are estimates (amber)](docs/img/viewer.jpg)

**Highlights**

- **Measured, not claimed:** **3,880 of 3,900 randomised buildings round-trip at 1 mm** across 13 perturbations, including a 30° rotated drawing, erased or renamed layer names, walls drawn as loose lines or cut at every opening, deleted door/window tags, and a *messy* row that composes them with grid lines, dimensions, hatches and furniture. A name-based baseline reader drops to **0 / 300** when layer names are erased. See the [benchmark](#benchmark), including the row that fails and [one change to the comparison method](docs/benchmark/README.md) (3,809 under the earlier one; both counts are reported on every row). The audits found a blind spot in this benchmark's own shape comparison; fixing it turned 11 passes in two rows into failures, and two reader fixes then won them back ([audit benchmark](docs/benchmark/audits.md)).
- **An audit that does not trust the pipeline:** generated sections are checked against the *raw* draft plan
  file at 1 mm, never against the model. Mutation tests prove the audit fails when it should ([ADR 0004](docs/adr/0004-independent-audit-channel.md)).
- **Questions, not guesses:** whatever the drawing does not state comes back as a question. Every model field carries
  its source and confidence, and the [live 3D viewer](https://bahadirkilic1925.github.io/archplan-core/viewer/) colours the building by confidence.
- **A written engineering method:** a [methodology handbook](docs/methodology/) (~13,000 words) on measure-first
  development, reading messy architectural DXF, separating architect decisions from derived facts, and
  running AI agents for diagnosis.

## Quick start

```bash
pip install -e .[dev]
archplan demo --shape T --storeys 2 --out out     # shapes: dikdortgen | L | T | U
archplan run your_plan.dxf --out out --sill 0.9   # your own draft plan; declarations are flags
archplan bench --n 300                            # randomised benchmark, 13 rows (≈20 min)
pytest --cov                                      # 346 tests; CI fails under 85 % coverage
ruff check . && mypy                              # both run in CI and must be clean
```

`out/` then holds the draft plan, two sections, four elevations, the roof plan, an IFC 4.3 model, a door/window
schedule and a room area table (CSV + one DXF sheet), `model.json`, `AUDIT.json` (independent audit) and
`QUESTIONS.md`, the open questions the pipeline
could not answer from the drawing. Open `docs/viewer/` through any static server
(`python -m http.server`) and load the `model.json` to inspect the model in 3D.

### Python API

The `archplan` package is the English entry point; it returns the same objects the pipeline uses.

```python
import archplan

decl = archplan.Declarations(storey_height_m=3.0, plinth_m=0.45, roof_pitch_pct=33, eaves_m=0.6)
summary = archplan.run("draft.dxf", "out", decl, sill_m=0.9)      # whole chain + every audit

read = archplan.read_plan("draft.dxf", sill_m=0.9)                # or step by step
building, questions = archplan.build_model(read, decl)            # questions: what the drawing did not settle
archplan.write_ifc(building, "model.ifc")
schedule = archplan.opening_schedule(building)                    # D1, W1 ... with width, height, sill, count
```

The audits are exposed too (`audit_section`, `audit_elevation`, `audit_roof_plan`, `audit_dimensions`); they take
file paths, never a model. `tests/test_api.py` checks that the step-by-step model is byte-identical to the one `run`
writes.

## Pipeline

```
draft DXF ──► algi/okuma   geometry-first reader          (DXF → reader dictionary + questions)
          ──► algi/a1      adaptor + structure            (→ building model: walls, columns, openings,
                                                              rooms, slabs, beams, roof)
          ──► bina/        model schema, invariants, geometry kernels, IFC export
          ──► turet/       sections · elevations · roof plan (from the model only, never from DXF)
          ──► dogrula/     synthetic generator, metamorphic tests, benchmark, independent audit
```

The audit reads two files, the raw draft plan and the generated section. It shares no code path with the
reader or the generators.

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
| Door/window schedule of the read model equals the truth's, type by type and storey by storey (8 buildings × 3 perturbations; the adapted house against its design); net room areas within perimeter × 1 mm of the truth's clear space | `tests/test_liste.py`, `tests/test_turev_ev.py` |
| Wall and column union: one body per storey, exactly one hole per room (examples) | `tests/test_birlesme.py` |
| Independent audit: section vs raw plan at 1 mm, through doors too; fails on a 5 mm shift, a deleted wall, a plan without units | `tests/test_denetim.py` |
| Stairs (G1): riser lines read at 1 mm (4 shapes × 9 perturbations, max 0.25 mm), direction from step numbers or a question; the section draws each riser where the cut crosses it in the plan; the section audit re-reads risers from both FILES and fails on a riser 5 mm off, a riser missing in the plan, a missing flight, risers 3 % too low, and a flight rising the wrong way | `tests/test_merdiven.py` |
| Elevation audit: openings on each facade FILE vs the raw plan at 1 mm, with the audit's own visibility rule (ray casting from the viewer, the style's declared hiding ratios); passes on every demo shape incl. a setback; fails on a window 5 mm off, a deleted window, and hidden windows that are drawn | `tests/test_gorunus_denetim.py` |
| Roof-plan audit: the eaves outline in the roof-plan FILE vs the raw plan's top storey offset by the declared eaves, 1 mm; fails on eaves 5 mm off, 5 mm too wide, or a roof on the wrong storey's outline (setback) | `tests/test_cati_denetim.py` |
| Dimension audit: every DIMENSION on sections and elevations re-measured from the geometry drawn in the same file at 1 mm (text, anchoring, storey chain, overall height and width); fails on a wrong text, a point 5 mm off, a missing chain link, a body 5 mm wider; passes with and without a plinth (ground slab below ±0.00) | `tests/test_olcu.py` |
| Audits on line-drawn and cut walls (V7): one building drawn three ways gives the audit the same cut intervals and facade openings at 1 mm; the full chain passes on each style; a cut wall 5 mm off, a deleted window and eaves 5 mm off still fail on a line-drawn plan; grid lines, door leaves and stair flights are not walls, one tag names one opening, a 30x60 column is not a window, a door gap is read from its swing arc | `tests/test_ham_plan.py` |
| Door/window tags in both forms, `K3(100/210)` (most real drafts) and `K1 90/210`: one table pins the grammar for the reader and both audit modules; a retagged draft gives the same model and passes every audit; structural tags (PZ, SZ, PB) and bare column sizes are not tags; an F tag asks door or window | `tests/test_dograma_etiketi.py` |
| English API (`archplan`) builds a model byte-identical to the pipeline's and its audits return the pipeline's numbers | `tests/test_api.py` |
| CLI end to end (`archplan demo`, `archplan run`) | `tests/test_cli.py` |

## Benchmark

Each case is a random building with known truth: shape T / L / U / rectangle, 1–4 storeys, setbacks, wall
150–300 mm and column 300–500 mm, and in most multi-storey cases a straight stair flight of 16–18 risers on every storey
but the top (its risers are compared line by line, in order, so a flight read the wrong way fails). It is written to DXF, the file is perturbed independently of the reader, and the result is read back and compared
element by element. Command: `archplan bench --n 300 --seed 7`. Threshold: **1 mm, fixed before the run.** Denominator:
cases attempted, so crashes and missing models count as failures. Per-case data: [docs/benchmark](docs/benchmark/).

| perturbation | passed / cases | failure classes | median err (mm) | max err (mm) | median questions | s/case | origin-anchored ¹ |
|---|---|---|---|---|---|---|---|
| `none` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.277 | 300 |
| `units_mm` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.266 | 300 |
| `no_layers` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.254 | 300 |
| `renamed_layers` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.261 | 300 |
| `rot_0.5` | **300 / 300** | — | 0.0985 | 0.1923 | 3.0 | 0.273 | 300 |
| `rot_30` | **300 / 300** | — | 0.0703 | 0.153 | 3.0 | 0.28 | 300 |
| `jitter_0.1` | **300 / 300** | — | 0.1647 | 0.2868 | 3.0 | 0.27 | 300 |
| `jitter_0.5` | **280 / 300** | over_1mm 20 | 0.728 | 1.3146 | 3.0 | 0.287 | 209 |
| `no_tags` | **300 / 300** | — | 0.0 | 0.0 | 20.0 | 0.232 | 300 |
| `line_pairs` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.262 | 300 |
| `broken_walls` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.308 | 300 |
| `clutter` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.472 | 300 |
| `messy` | **300 / 300** | — | 0.1728 | 0.2852 | 3.0 | 0.454 | 300 |

¹ passed when the model's origin convention (floor-0 wall bbox min) is compared with the truth's instead of aligning the building by one translation; see docs/benchmark/README.md.

How to read it:

- `no_tags` passes because the pipeline **refuses** to model openings whose size is not written. It raises one question each
  (median 20 questions) instead of inventing heights.
- `line_pairs`: walls arrive as loose LINEs up to the column faces, as office drafts draw them. Parallel lines are
  paired into wall bodies, unit-free and name-free. Wall segmentation is a modelling choice there, so the row
  compares the load-bearing body (walls + columns) at 1 mm. Before this reader: 0 / 20 on the development seed.
  On 5 Dec 2026 this row dropped to 292 / 300: in T plans the reader **invented a wall** closing the junction, and the
  comparison, which measured between vertices only, had scored it 0.0 mm. The audit benchmark caught it (a section
  showed a wall the raw plan does not have). The comparison now also measures the width of the symmetric difference
  ([details](docs/benchmark/README.md)), and the reader was fixed the same day: a line pair is a wall only if the
  *distance between the lines* is a wall thickness (it had checked the rectangle's short side, so two 25 cm end lines
  4.2 m apart passed). A second fix: wall faces repeated on every sheet are not a stair flight (R1e). 292 → 300;
  `messy` 297 → 300.
- `broken_walls`: every wall is cut at its openings; a window keeps its glazing rectangle in the gap, a door leaves
  an empty gap with a leaf line and a swing arc. Pieces are re-joined only where the gap agrees with the written
  width of a nearby tag within 5 mm, so geometry and text must both say so. Before: 0 / 20 on the development seed.
  The last failing case ([#2](https://github.com/bahadirkilic1925/archplan-core/issues/2)) was a U plan whose 3000 mm
  courtyard gap lies on the same face lines as two walls: that untagged gap rejected the whole chain. It now ends the
  chain instead, and the confirmed part before it is merged (299 → 300 / 300).
- `clutter` adds what real drafts carry and the reader must ignore: a structural grid through every column, dimensions,
  column hatches, furniture blocks, area labels and notes. `messy` draws one wall style per case (polygons, loose
  line pairs, or cut at openings) and composes it with clutter, office layer names, 0.5° rotation and 0.1 mm noise.
  Before the fixes on the development seed: `clutter` 7 / 30, `messy` 0 / 30. Grid lines were being paired into
  4 m thick "walls". Not covered: furniture drawn as loose polylines, duplicate storey sheets.
- `jitter_0.5` is the row that still fails. 20 of 300 buildings miss 1 mm when every vertex carries σ = 0.5 mm noise
  (91 with the origin-anchored comparison, last column). The threshold was **not** relaxed. The comparison method
  changed once, after results were seen; [docs/benchmark/README.md](docs/benchmark/README.md) gives the reason, an
  oracle bound and every step, and the old count stays in the table. Issue [#5](https://github.com/bahadirkilic1925/archplan-core/issues/5) tracks the rest.

### Before / after: issues R4 and R5, same seed, same denominator

| row | before | after | what changed |
|---|---|---|---|
| `jitter_0.5` | **0 / 300**, median 2.53 mm | **209 / 300**, median 0.90 mm | faces of all elements in a storey clustered onto shared lines; a door/window's written width is used when it agrees with the drawn width within 5 mm (otherwise CONFLICT); dominant axis weighted by length² |
| `jitter_0.1` | 300 / 300, max 0.81 mm | 300 / 300, max **0.36 mm** | same |
| median questions | 5 | **3** | storeys now align on ≥ 3 stacked columns instead of asking ([R4](https://github.com/bahadirkilic1925/archplan-core/issues/4)) |
| all other rows | 300 / 300 | 300 / 300 | no regression |
| `jitter_0.5`, comparison aligned by one translation per building | 209 / 300 | **280 / 300**, median 0.73 mm | the origin convention's own estimation error (median 0.22 mm, max 0.90 mm) is no longer charged to every element; [why](docs/benchmark/README.md) |
| wall unions at junctions ([V6](docs/ROADMAP.md)) | 1–11 parts, 0–3 holes for 5–6 rooms (examples) | **one body, one hole per room** | wall ends seated 0.1 mm into the column or wall they stop at; cost: max error on rotated rows +0.05 mm (`rot_0.5` 0.137 → 0.192), pass counts unchanged |

The changes were developed on a different seed (11, n = 30). The table above is the untouched seed 7, as in
[measure-first development](docs/methodology/measure-first-development.md) (panel for development, held-out data for the claim).
Earlier runs are archived in [docs/benchmark/history](docs/benchmark/history/).

### Why geometry first: a name-based baseline on the same benchmark

The same pipeline with only the classification step swapped for a layer-name dictionary (`DUVAR`, `WALL`, `A-WALL`,
`KOLON`, `KAPI`, `PENCERE`, …):

| perturbation | passed / cases | failure classes | median err (mm) | max err (mm) | median questions | s/case |
|---|---|---|---|---|---|---|
| `none` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.14 |
| `no_layers` | **0 / 300** | no_model 300 | None | None | 2.0 | 0.073 |
| `renamed_layers` | **9 / 300** | element_count 38, floor_count 52, no_model 139, opening_type 62 | 0.0 | 0.0 | 4.0 | 0.094 |

The baseline is perfect while drawings use its names, and loses the building when they do not. `renamed_layers` draws
one alias per role from a pool of naming styles (`TUĞLA`, `perde`, `BETONARME`, `Doğrama`, `0`, …). The pool is
our illustrative choice, not a measured distribution.

Defects this suite found while the repository was being assembled:

- **The synthetic generator had a defect.** At re-entrant corners of T and U plans two wall bodies touched at a
  single point, so the room never closed. The reader now treats walls *plus columns* as the enclosing body,
  which is architecturally correct anyway.
- **"Net room" was a definition gap, not a reader bug.** The generator's rooms ignored the corners of
  columns that stick out of the walls. The test's truth is now derived from the generator's own columns,
  never from the reader's output, so the test was not bent to fit the code.
- **The audit was weaker than it looked.** Its first mutation test (delete a wall from the section) passed,
  because the beam above the wall covered the same interval. The audit now samples at floor level, where
  a plan cut is.
- **A numerical failure in a rotated drawing.** In benchmark row `rot_30`, case 213, the wall was 300 mm thick,
  exactly as deep as its window. GEOS returned a *zero* intersection for those near-coincident rectangles, so
  a window was read as a wall. Fixed with a negligible epsilon, and the case is now a regression test.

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

- The reader handles walls as closed polygons, as their own line pairs or cut at openings, columns, openings,
  straight stair flights and TEXT/MTEXT. A merged wall outline (faces split at T-junctions), blocks, hatches and
  dimension entities are not read yet.
- Stairs: straight single flights only. Landings, dog-leg and winding stairs are not modelled. They become a
  question ("the stair goes on", or "storey ÷ risers is not a riser height"), so no riser height is guessed. Reader
  and audit share two conventions: one drawn line per riser with the last at the floor above, and, of a twin line,
  the upper one is the riser. Measured on 24 real drafts: no numbered flight had fewer lines than step numbers. Most
  real stairs continue past a straight run, so today they come out as questions
  ([stairs on real drafts](docs/benchmark/stairs-real-drafts.md)).
- Storey alignment uses column anchors; without three stacked columns it falls back to the wall envelope's centre
  and asks a question.
- Interior rooms come only from enclosed regions. A region holding two room names is reported, not split.
- The audits read all three wall drafting styles (closed polygons, loose line pairs, walls cut at openings) with a
  reading of their own ([audit benchmark](docs/benchmark/audits.md), seed 7, n = 30 per row): every row passes every
  channel. The last four failures, roof plans 5–21 mm off in the composed `messy` row, were the audit's own errors
  (noise at a reflex corner, a wall stub outside its wall rule). The audits also caught pipeline errors that the main
  benchmark could not see (an invented T-junction wall, a stair invented from grid lines, which also crashed section
  generation); both are fixed. Since R1e the main benchmark compares stairs too, so an invented flight fails there.
- **A convention the audit shares with the reader.** On walls drawn as loose lines or cut at openings, the audit
  accepts an opening only if a tag within 2 m states its width within 5 mm. Both channels use the same tag grammar
  (`K1(90/210)` or `K1 90/210`, width/height in cm; only K, P and F are doors/windows) and the same 600 mm upper bound
  on wall thickness. A single wrong tag is still
  caught: the reader asks a CONFLICT question and the audit, not finding the opening, fails the elevation. A wrong
  *convention* is not caught: if an office writes tags in mm or height first, both channels misread alike. On walls
  drawn as closed polygons the audit still uses tags to tell doors from windows. On 24 real drafts, 1,040 of 1,093
  typed tags are written `TYPE(W/H)`; until 6 Dec 2026 reader and audits read only `TYPE W/H`, 15 tags in all
  ([tags on real drafts](docs/benchmark/tags-real-drafts.md)). How often tags and drawings disagree on real drafts is
  not measured yet: that needs the whole reader on real drafts (R8).
- No foundations or sheet packaging in this release.

## Roadmap

Written as [issues](https://github.com/bahadirkilic1925/archplan-core/issues) with measurable acceptance criteria (also in [docs/ROADMAP.md](docs/ROADMAP.md)). The next items are
merged wall outlines, door and window blocks, room splits, foundations, noise-robust classification (the failing
`jitter_0.5` row) and a public-dataset benchmark.

## Documentation

| | |
|---|---|
| [Methodology handbook](docs/methodology/) | measure-first development · reading architectural DXF · architect decisions vs derived facts · parallel diagnosis with AI agents |
| [Architecture decisions](docs/adr/) | five ADRs, each with the alternative that was rejected |
| [3D viewer (live)](https://bahadirkilic1925.github.io/archplan-core/viewer/) | static three.js viewer for `model.json`, with colour-by-confidence and per-element provenance on hover |
| [Benchmark data](docs/benchmark/) | every case with its parameters, result and failure class |

## Repository layout

| Path | Contents |
|---|---|
| `archplan/` | English public API: `run`, `read_plan`, `build_model`, `Declarations`, schedules, IFC, audits |
| `algi/okuma/` | standalone geometry-first DXF reader |
| `algi/a1/` | reader dictionary → model; outline, structure (slabs, beams, roof), sheet-leak repair |
| `bina/` | model schema (pydantic), invariants, geometry (polygons, prisms, straight skeleton), IFC export |
| `turet/` | section, elevation and roof-plan generators; DXF writer; style catalog |
| `dogrula/` | synthetic generator and DXF writer, metamorphic checks, benchmark, independent audit |
| `kurallar/` | tolerances and structural defaults (data, not code) |
| `pipeline.py`, `cli.py` | the chain as one function, and the `archplan` command |

Internal identifiers are Turkish, since the product serves Turkish practices; the `archplan` package is the English API. A short glossary: *bina* building ·
*kat* storey · *duvar* wall · *kolon* column · *boşluk* opening · *kapı/pencere* door/window ·
*mahal* room · *çatı* roof · *kesit* section · *görünüş* elevation · *soru* question ·
*kaynak/güven* source/confidence · *beyan* declaration.

## License

[GNU AGPL-3.0](LICENSE). You may use, study and modify the code. If you run a modified version as a network
service, you must publish your changes under the same license. For other licensing, open an issue.
