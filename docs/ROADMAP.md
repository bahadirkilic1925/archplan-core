# Roadmap

Each item is written as an issue: why it matters, and a measurable acceptance criterion. Following the
measure-first rules, "done" means the benchmark or the audit says so, not that the code exists.

## Reader (algi/okuma)

**R1 · Line-pair walls.** Most real drafts draw walls as two parallel LINEs, not closed polylines.
*Accept:* new benchmark perturbation `line_pairs` (synthetic walls exploded to lines) reaches ≥ 299/300 at 1 mm.
The existing rows do not regress.
*Reopened 5 Dec 2026:* 292 / 300 once the comparison also measures area (it measured vertices only). The 8
failures are T plans where the reader closes the junction with a wall that is not drawn.

**R1d · No wall across a T junction.** *Done* (5 Dec 2026). *Accept:* `line_pairs` and `messy` ≥ 299/300 under the
new comparison; the audit benchmark's two `line_pairs` section failures (cases 11 and 26, seed 7) pass.
*Result:* `line_pairs` 300 / 300, `messy` 300 / 300 (with R1e); audit `line_pairs` 30 / 30 on every channel. Cause:
the line-pair filter tested the rectangle's short side instead of the distance between the lines.

**R1e · No stair from grid lines.** On `clutter` the reader made a 52 × 20 m flight of the structural grid, marked
DOGRULANDI. *Accept:* the main benchmark compares stairs (count, riser lines at 1 mm); `clutter` and `messy` stay ≥
299/300 with it; audit benchmark `clutter` case 7 and `messy` case 10 pass.
*Done* (6 Dec 2026). 5 Dec: a run whose rectangle wholly holds a closed polygon is not a flight; the audit cases pass
(`clutter` and `messy` section 30 / 30) and the 24 real drafts give the same 219 runs. 6 Dec: the main benchmark
compares stairs. Most multi-storey cases carry a straight flight (from a stream of its own, so the other parts of each
case do not change); flight count per storey, riser count, every riser line at 1 mm in order, riser height.
*Result:* seed 7 3,880 / 3,900, every row's count and maximum error unchanged, `clutter` and `messy` 300 / 300;
dev seed 11 every row 300 / 300 but `jitter_0.5` 277 (the same 23 cases without stairs). Mutation tests: a reversed
flight, a riser 2 mm off, a missing riser and an invented flight each fail the case.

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

**R9 · Door/window tags as real drafts write them.** *Done* (6 Dec 2026). On 24 real drafts 1,040 of 1,093 typed
tags are written `K3(100/210)`; reader and audits read only `K1 90/210`, the synthetic form (15 tags). The grammar is
shared, so no audit could notice. *Accept:* both forms read by the reader and both audit modules; structural families
in the same form (PZ, SZ, PB) and bare sizes are not tags; a synthetic draft retagged to `TYPE(W/H)` gives the same
model and passes every audit. *Result:* 15 → 1,025 tags read (the other 68 are structural); undoing the change in
any of the three modules fails a test ([report](benchmark/tags-real-drafts.md)).

**R8 · The whole reader on the 24 real drafts.** The stair and tag measurements read only what they needed. On the
first real draft the whole reader ran 16 minutes and produced no storey (the unit could not be inferred).
*Accept:* every draft read within a stated time, each one either a model or questions naming why; per-draft counts
of storeys, walls, openings and questions published; then the tag/drawing width disagreement rate.

## Generation (turet)

**G1 · Stairs from plan projection.** *Done.* A straight flight is read from the plan's riser lines (loose LINEs:
parallel, equal length, aligned ends, equal spacing; found before line pairing, so risers never become walls) and
its direction from the drafter's step numbers; without numbers the direction is a question and only the well is
modelled. Riser height = declared storey height / riser count; the slab above is open over the flight. When neither
A-A nor B-B runs along the flight, a section C-C is added along it (A-A and B-B never move). Each riser is drawn
where the cut line crosses that riser line in the plan, with the waist under the steps; a flight behind the line is
drawn as its stepped outline; a line across the flight cuts one tread. The section audit
re-reads the risers from the raw plan's LINEs with its own rule and from the section FILE, and checks count,
position, height and direction at 1 mm (7 mutations, each caught). Reading: 4 shapes x 9 perturbations within
0.25 mm (`tests/test_merdiven.py`); the fictional house has a 16-riser flight read and audited
(`tests/test_kurgu_ev.py`). Still open: landings and dog-leg or winding stairs, which need a landing
level the plan does not give (a question). Not independent: reader and audit share the riser-count convention (one
line per riser, the last at the floor above) and the twin rule (the upper line of a nosing twin is the riser).
*Measured on 24 real drafts* ([report](benchmark/stairs-real-drafts.md)):
- No numbered flight had fewer lines than step numbers.
- Steps are drawn as twin lines, which used to break the whole read; they are now read as one riser each.
- Step numbers sit anywhere on the tread; they are now read on the tread strip.
- Most runs continue into winders or a landing; these are now a question, as is any flight whose storey ÷ risers
  falls outside 140-220 mm.

**Next:** winders and landings, so that these real stairs are modelled instead of asked about.

**G2 · Dimension lines on sections and elevations.** *Done.* A storey chain, overall height and overall width as
DXF DIMENSION entities (cm, one decimal), placed only on levels that are drawn: where the facade has no line at the
plinth, the chain runs from ±0.00 to the first floor in one link rather than pointing at nothing (`turet/olcu.py`).
`dogrula/olcu_denetim.py` re-measures every dimension from the same file at 1 mm and is in `AUDIT.json`; examples:
fictional house 33 dimensions max 0.1 mm, adapted house 46 max 0.2 mm. Still open: opening widths and wall
thicknesses on sections.

**G3 · Foundation and plinth band.** The section currently ends at ±0.00.
*Accept:* a declared plinth height and foundation depth are drawn. Undeclared values become questions, not defaults.

## Verification (dogrula)

**V1 · Elevation audit.** *Done.* `gorunus_denetle` (dogrula/denetim.py) reads the raw plan and each facade file.
Plan openings by the audit's own rule (a polygon inside another with a door/window tag nearby), visibility by ray
casting from the viewer's line with the style's declared hiding and edge-on ratios, one shift per facade from the
wall envelope. Passes on all demo shapes (incl. a setback) and both examples; fails on a window 5 mm off, a deleted
window and hidden windows that are drawn (`tests/test_gorunus_denetim.py`). Not covered: opening heights (the plan
has no z; they come from tags), drafts whose walls are cut at openings (no enclosing polygon).

**V2 · Roof-plan audit.** *Done.* `cati_denetle` (dogrula/denetim.py): the eaves outline in the roof-plan file
against the raw plan's top storey outline offset by the declared eaves (mitre), at 1 mm. What counts as the outline
(closing 100 mm so doors stay open, opening 100 mm, Douglas-Peucker 30 mm) is a declaration in
`kurallar/degismez.yaml`, shared with the model and applied by the audit to the raw plan. Without it the first run
read 249 mm (column corners as eaves corners) and 4.3 m (sub-mm drafting slits split the top storey in two); both
were the instrument. Passes on all demo shapes, 12 random buildings and both examples (max 0.44 mm); fails on
eaves 5 mm off, 5 mm wider, and a roof on the ground floor's outline of a setback building.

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


**V6 · Zero-width slits at wall junctions.** *Done.* Measured cause: a wall is a rectangle in its own axis, its end
face is a few hundredths of a degree off the face it stops at, and model coordinates are quantised to 0.1 mm. That
left wedge slits of 0.0001–0.07 mm; the examples' wall-and-column unions had 1–11 parts and 0–3 holes for 5–6 rooms.
A shared edge is impossible on slanted lines after quantisation, so the original acceptance (snap to a shared edge)
was replaced: an end corner within 0.5 mm of a neighbour along the wall's axis is moved onto it and 0.1 mm in
(`bina/geometri/birlesme.py`); corners already on the face are not moved. Now every storey of both examples is one
body with exactly one hole per room (`tests/test_birlesme.py`, which fails with the step disabled).

**V7 · Audits on loose-line and cut walls.** *Done* (5 Dec 2026). `dogrula/ham_plan.py`: the audit's own
reading of solids and openings, by a method the reader does not use. Solids are the regions between the ink of
the lines, kept when an erosion by half of 600 mm removes them. Openings follow four rules, with the tag width as a
shared declaration. Audit benchmark (`python -m dogrula.denetim_benchmark`, seed 7, n = 30 per row, before → after):
- `line_pairs` elevation 0 → 29 / 30, section 13 → 28 / 30, roof 13 → 30 / 30;
- `broken_walls` elevation 0 → 30 / 30, roof 24 → 30 / 30;
- `messy` elevation 12 → 28 / 29.

Every remaining failure is triaged in [docs/benchmark/audits.md](benchmark/audits.md). Two defects in the old audit
were found on the way (floor frames, square columns), and one blind spot in the main benchmark's comparison.

**V8 · Roof plans 5–21 mm off on `messy`.** *Done* (6 Dec 2026). 4 of 29 cases, all three wall styles, rotation and
noise together. *Accept:* triaged with a cause; the side at fault fixed; `messy` roof ≥ 28 / 29.
*Result:* the audit was at fault, twice; the generated roof plans were right. (1) 0.1 mm noise left a zigzag at a
reflex corner, which the mitre closing of the audit's outline turned into a 90 mm chamfer (cases 9, 15, 19); the
outline is simplified by 0.2 mm first. (2) A 550 × 250 mm wall stub failed the audit's elongated-wall rule and moved
the origin 4.8 mm on a rotated drawing (case 20, also its right facade); a non-square compact rectangle as thick as
the walls is now a stub, the model's convention. Seed 7: `messy` elevation 29 → 30 / 30, roof 26 → 30 / 30, every
row 30 / 30 on every channel. Dev seed 11: `messy` elevation 27 → 30, roof 26 → 30.

**G4 · Section generation crash.** `messy` case 14 (seed 7): `GEOSException` in `kesit()` on an invalid prism.
*Accept:* no crash on the audit benchmark; the invalid prism is either repaired where it is made or raised as a
question. *Done* (6 Dec 2026). The prism was a stair well: the detector did not orient riser lines, so a first and
last riser drawn opposite ways made a zero-area bowtie well. On the 24 real drafts **25 of 219 wells** were such
bowties; now 0, with the same 219 runs and 55 directions. Riser lines are oriented along the flight (where the prism is
made); an element whose base is still invalid is not modelled but raised as a question (`geçersiz taban`, adaptor);
invariant D8 flags a model with one (in tests only: see V9, the invariants are not run in the pipeline). The reproduced crash (R1e rule disabled) no longer happens. Main benchmark
seed 7 unchanged. Tests: risers drawn backwards (well, risers, section C audit), an invalid base becomes a question,
D8; each fails when its fix is reverted.

**V9 · Run the model invariants in the pipeline.** `bina/degismez.kontrol` (D1 storey stacking, D2 column
continuity, D3 openings inside walls, D5 outline, D8 valid bases) is called only by tests; `pipeline.run` never calls
it, so a model breaking an invariant still produces drawings, and only the independent audits can catch it.
*Accept:* the pipeline runs `kontrol` and a violation becomes a question or stops the run, as each rule states; the
main benchmark and the audit benchmark are run before and after, and every row that changes is explained.

## Product surface

**P1 · Viewer: section planes.** An interactive cutting plane in the 3D viewer that matches the generated
sections.
*Accept:* the plane position equals the section line used for `10_section_*.dxf`.

**P2 · Viewer: open-questions panel.** List `sorular` in the viewer and highlight the element each question is about.
*Accept:* every question with an element id highlights exactly that element.

**P3 · Packaging.** Wheels on PyPI, `archplan run` documented with a real-world-style example (synthetic).
*Accept:* `pip install archplan-core && archplan demo` works on a clean machine (CI job).

**P4 · Schedules.** *Done.* A door/window schedule (types by kind, width along the wall, height, sill; counts per
storey) and a room area table (net room areas, gross storey outline), as CSV and one DXF sheet, from the model only
(`turet/liste.py`). Checked against the generator's truth on 8 buildings × 3 perturbations and against the adapted
house's design. Still open: keeping the drafter's own tag text (K1, P3) in the model so the schedule can list it,
and jurisdiction-specific area rules (left to the user on purpose).
