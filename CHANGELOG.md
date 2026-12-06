# Changelog

All notable changes to this project. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/);
versions follow [Semantic Versioning](https://semver.org/). Every claim of improvement cites the benchmark (seed 7,
n = 300 per row, 1 mm) or an audit, before and after; see [CONTRIBUTING](CONTRIBUTING.md).

## [Unreleased]

### Changed
- **Benchmark numbers corrected: 3,880 → 3,869 / 3,900** (seed 7). The shape comparison measured between vertices
  only, so a wall the reader invents between two existing corners scored 0.0 mm. It now also measures the width of
  the symmetric difference. `line_pairs` 300 → 292, `messy` 300 → 297; the other 11 rows are unchanged. The v0.1.0
  figure below was wrong for those two rows. Old table: `docs/benchmark/history/2026-12-03_before-shape-width_table.md`.

### Fixed
- **Reader and audits: door/window tags written `K3(100/210)` (R9).** Both read only `K1 90/210`, the form the
  synthetic drafts write. On 24 real drafts 1,040 of 1,093 typed tags use brackets: 15 were read, now 1,025 (the
  other 68 are structural families such as PZ shear walls, kept out by a K/P/F whitelist). An F tag gives the size
  and asks whether it is a door or a window. Synthetic drafts are unchanged (same model with either form).
- **Reader: no wall across a T junction (R1d).** A line pair is a wall only if the distance between the two lines is
  a wall thickness (50–600 mm). The filter looked at the rectangle's short side, so the two end lines of the walls
  either side of a narrow T stem (25 cm long, 4.2 m apart) made a 25 × 420 cm wall. Seed 7: `line_pairs` 292 → 300,
  `messy` 297 → 300 (with the next fix); the other 11 rows identical. Total 3,869 → 3,880 / 3,900.
- **Reader: no stair from wall faces or grid lines (R1e).** A run of equal parallel lines whose rectangle wholly holds
  a closed polygon (window, column, wall) is not a flight. Before, the inner faces of a U plan's side walls, one per
  sheet, made an 8-riser "flight", and grid lines a 52 × 20 m one. On the 24 real drafts the stair detector finds the
  same 219 runs, 55 with direction settled, as before. This false flight also caused the section crash on `messy`
  case 14 (G4), found by bisection.
- **Stair wells drawn as bowties (G4).** The stair detector did not orient riser lines; a first and last riser drawn
  opposite ways gave a zero-area, self-intersecting well, which crashed section generation. On the 24 real drafts 25
  of 219 wells were invalid; now 0, the same 219 runs and 55 directions. An element with an invalid base is now a
  question (`geçersiz taban`) instead of a model element, and invariant D8 flags such a model (the invariants run in tests, not yet in the pipeline:
  roadmap V9). Main benchmark seed
  7 unchanged.
- **Benchmark compares stairs (R1e).** The random buildings had no stairs and the comparison ignored them, so an
  invented flight could pass. Most multi-storey cases now carry a straight flight drawn from its own random stream;
  flight count, riser count, every riser line at 1 mm in order and riser height are compared. Seed 7: 3,880 / 3,900,
  every row's count and maximum error unchanged (`clutter`, `messy` 300 / 300; acceptance was ≥ 299).
- **Audit: roof plans of the `messy` row (V8).** Two instrument defects, the generated roof plans were right. Noise
  at a reflex corner became a 90 mm chamfer in the audit's own outline (now simplified by 0.2 mm before the mitre
  closing), and a non-square wall stub fell outside the audit's wall rule, moving the origin 4.8 mm on a rotated
  drawing. Audit benchmark seed 7: `messy` elevation 29 → 30 / 30, roof 26 → 30 / 30; every row now passes every
  channel. `--cases FROM TO` runs a long row in slices.
- Audit floor frames: a long outer wall holding three windows was taken for a sheet frame (4-storey T/U plans read
  as 16–20 storeys).
- Audit openings: a square column as thick as its wall was taken for a window or door.

### Added
- Audits read walls drawn as loose line pairs or cut at every opening (V7, `dogrula/ham_plan.py`). Audit benchmark
  `python -m dogrula.denetim_benchmark` with the table and a triage of every failure in `docs/benchmark/audits.md`.
  Seed 7, n = 30, before → after: `line_pairs` elevation 0 → 29 / 30, `broken_walls` elevation 0 → 30 / 30,
  `messy` elevation 12 → 28 / 29.
- Stairs from plan projection (G1): straight flights read from the plan's riser lines and step numbers (without
  numbers the direction is a question); sections draw each riser where the cut crosses it in the plan, flights behind
  the cut as their stepped outline; the section audit checks risers from both files (count, position, height,
  direction) at 1 mm.
- Section C-C along the stair flight when neither A-A nor B-B runs along it; A-A and B-B are unchanged.
- The floor slab above a flight is open over its well.
- The fictional house has a 16-riser flight in its stair room; section C-C in the example.
- Stairs measured on 24 real drafts ([report](docs/benchmark/stairs-real-drafts.md)). Three drafting habits the
  synthetic drafts did not have are now handled:
  - Steps drawn as twin lines (nosing + riser) are read as one riser each, by the reader and by the audit's own rule.
    Before, the 3 cm twins were paired as walls and the whole draft produced no model.
  - Step numbers anywhere on the tread count. Before, no real flight's direction was settled.
  - A run the stair continues past (number N + 1 nearby) is a question (`merdiven devamı`), and so is a flight
    whose storey ÷ risers is outside 140-220 mm (`merdiven rıht yüksekliği`). Before, both gave a silently wrong
    riser height.
- The synthetic writer can draw nosing twins (`dxf_yaz(..., burun_mm=)`).

## [0.1.0] - 2026-12-02

First tagged release. Not published to PyPI; install from source (`pip install -e .`).

### Reading (draft floor-plan DXF → model)
- Geometry-first reader: walls, columns, door/window openings, rooms and sheet frames are classified by shape;
  layer names only add score. The drawing unit is inferred from wall thickness and cross-checked with `$INSUNITS`.
- Walls drawn as loose line pairs (R1), walls cut at every opening (R2), rectangular columns, noisy and rotated
  drafts (R5), storeys stacked by column anchors (R4), sheet-leak repair between neighbouring storey sheets.
- Unknowns come back as questions (sill height, storey alignment, two room names in one region); provisional
  values are marked and visible.
- Wall ends seated on the element they stop at, so the wall union has one hole per room (V6).

### Model
- pydantic building model with `kaynak` (source) and `guven` (confidence) on every element; invariants checked on
  every build. Straight-skeleton roof; slabs, beams, parapets; IFC 4.3 export re-opened and triangulated.

### Drawings (from the model only)
- Two sections, four elevations, roof plan; line weight separates cut / beyond / far.
- Storey, overall-height and width dimensions on sections and elevations (G2).
- Door/window schedule (types D/W/O by width, height, sill) and room area table, as CSV and one DXF sheet.

### Verification
- Independent audits that read FILES only, never the model: section vs raw plan, elevation openings vs raw plan
  (V1), roof-plan eaves vs raw top storey + declared eaves (V2), every dimension re-measured from its own drawing.
  Each has mutation tests that show it fails when it should.
- Benchmark: **3,880 / 3,900** randomised buildings round-trip at 1 mm over 13 perturbations (3,809 when the
  model's origin is compared instead of aligning each building by one translation; both counts are on every row).
  `jitter_0.5` is the open row: 280 / 300.

### Quality
- English public API in the `archplan` package (`run`, `read_plan`, `build_model`, `Declarations`, schedules,
  IFC, audits); the step-by-step model is byte-identical to the pipeline's.
- ruff and mypy clean and enforced in CI; tests with a coverage gate (fails under 85 %, measured 91 %);
  benchmark smoke run on every push with numeric warnings as errors.

### Fixed
- Storey dimension chain started at ±0.00 while the overall height started at the lowest drawn line, so on a
  building without a plinth the chain was 120 mm short; found by the dimension audit on `archplan demo`. The demo
  now exits non-zero when any audit fails, and CI checks the dimension audit.

### Removed
- `olcut/`, a measurement-contract schema nothing imported.

[Unreleased]: https://github.com/bahadirkilic1925/archplan-core/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/bahadirkilic1925/archplan-core/releases/tag/v0.1.0
