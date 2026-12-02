# Roadmap

Each item is written as an issue: why it matters, and a measurable acceptance criterion. Following the
measure-first rules, "done" means the benchmark or the audit says so, not that the code exists.

## Reader (algi/okuma)

**R1 · Line-pair walls.** Most real drafts draw walls as two parallel LINEs, not closed polylines.
*Accept:* new benchmark perturbation `line_pairs` (synthetic walls exploded to lines) reaches ≥ 299/300 at 1 mm.
The existing rows do not regress.

**R1b · Walls drawn as one merged outline.** R1 reads walls drawn as their own line pairs. Many drafts draw the
merged outline instead, so a wall face is split into pieces at every T-junction and one long outer line faces several
inner segments. That needs pairing *by interval*, not one partner per line.
*Accept:* perturbation `merged_outline` ≥ 299/300 (body at 1 mm). The fictional house can then be drafted that way.

**R1c · Furniture drawn as loose polylines; duplicate storey sheets.** The `clutter` row puts furniture in blocks,
as most offices do. Exploded furniture (a 45×45 cm chair as a closed polyline) would read as a column, and a sheet
drawn twice would read as an extra storey. *Accept:* rows `furniture_exploded` and `duplicate_sheet` ≥ 299/300,
with the duplicate raised as a question rather than silently dropped.

**R2 · Walls broken at openings.** Real plans interrupt the wall at a door and close it with jamb lines.
*Accept:* perturbation `broken_walls` ≥ 299/300. Door width read from the gap matches the tag at 1 mm.

**R3 · Door and window blocks.** Read INSERT blocks (and their attributes) as openings. Use geometry first
and the block name only as a prior.
*Accept:* perturbation `opening_blocks` ≥ 299/300. The test with layer names erased still passes.

**R4 · Column-anchored storey alignment.** Replace envelope-centre alignment (a question today) with a
column-trace match between storeys.
*Accept:* the `kat hizalaması` question disappears when ≥ 3 columns match within 1 mm. A deliberately shifted
upper floor is detected as a setback and raised as CONFLICT.

**R5 · Noise-robust classification.** Benchmark `jitter_0.5` passes 0/300 at 1 mm, because vertex noise propagates
unchanged. Add orthogonality / parallelism regularisation with an explicit, reported snap tolerance.
*Accept:* `jitter_0.5` ≥ 290/300 at 1 mm. `none` and `rot_*` rows stay at their current values. Every
snapped vertex is listed in the report.

**R6 · Units without $INSUNITS and with a wrong header.** Perturbation that writes a misleading header.
*Accept:* geometry wins, and exactly one `birim` question is raised per drawing.

**R7 · Room splits from partition walls and room tags.** Today one closed region holding two names is reported, not split.
*Accept:* synthetic generator emits interior partitions. Rooms are matched at 1 mm, and two names without a partition
are still reported, not split.

## Generation (turet)

**G1 · Stairs from plan projection.** Section through a stair: steps from the plan's tread lines.
*Accept:* synthetic stairs. Riser count and tread positions match the plan projection at 1 mm and are audited
by the independent channel.

**G2 · Dimension lines on sections and elevations.** Overall and storey dimensions as DXF DIMENSION entities.
*Accept:* every dimension value is re-measured from the drawn geometry by the audit and agrees at 1 mm.

**G3 · Foundation and plinth band.** The section currently ends at ±0.00.
*Accept:* a declared plinth height and foundation depth are drawn. Undeclared values become questions, not defaults.

## Verification (dogrula)

**V1 · Elevation audit.** Extend the independent audit to elevations: opening positions on each façade
against the raw plan projected onto that façade's axis.
*Accept:* passes on all demo shapes, and mutation tests fail on a 5 mm shifted window and on a hidden window
that is drawn.

**V2 · Roof-plan audit.** Eaves outline in the roof plan against the raw plan outline offset by the
declared eaves.
*Accept:* 1 mm agreement, and a mutation test.

**V3 · Public-dataset benchmark.** Run the reader on a license-compatible public CAD floor-plan dataset.
There is no 1 mm truth there, so report physical consistency (closed rooms, stacked storeys, openings in walls) with
denominators.
*Accept:* a reproducible script and a table in `docs/benchmark/`. Dataset license recorded.

**V4 · Benchmark history.** Store each benchmark run with commit hash and date. CI compares against the last
run and fails on any row regression.
*Accept:* CI job fails on an injected regression and passes otherwise.

**V5 · Shapely buffer warnings. Guarded, not reproduced.** Earlier runs emitted
`RuntimeWarning: divide by zero encountered in buffer`. After the roof-skeleton fix for zero-length edges, 780 cases
(13 rows × 30, seeds 7 and 11) run with `-W error::RuntimeWarning` without a single warning. CI now runs the benchmark
smoke that way with `--strict`, so a reappearance fails the build with the case that caused it.


**V6 · Zero-width slits at wall junctions.** On noisy drafts the model's wall union keeps floating-point slits
(~1e-9 mm) at T-junctions: no area, but they change the union's topology and fool vertex-based Hausdorff checks.
*Accept:* wall bodies that touch within 1e-6 mm are snapped to a shared edge, and the wall union of the fictional
house has exactly one hole per room.

## Product surface

**P1 · Viewer: section planes.** An interactive cutting plane in the 3D viewer that matches the generated
sections.
*Accept:* the plane position equals the section line used for `10_section_*.dxf`.

**P2 · Viewer: open-questions panel.** List `sorular` in the viewer and highlight the element each question is about.
*Accept:* every question with an element id highlights exactly that element.

**P3 · Packaging.** Wheels on PyPI, `archplan run` documented with a real-world-style example (synthetic).
*Accept:* `pip install archplan-core && archplan demo` works on a clean machine (CI job).
