# Stairs on real drafts: what the synthetic tests did not show

G1 (stairs from plan projection) was built and tested on synthetic drafts. Its reader and its audit share one
convention: one drawn line per riser, the last line at the floor above, so riser height = storey height / line
count. A convention both channels share cannot be checked by either of them. So we measured it on real drafts.

**Corpus.** 24 real draft floor plans from one architectural practice. They are not published; only the counts below
are. Measured on 3 December 2026.

**Scope.** Only stair-layer lines and step-number texts were read, to keep the scan fast. The reader itself does not
use layer names. These numbers measure the stair detector, not the whole pipeline on those files.

## 1. The convention itself

A separate script counted numbered flights. It does not use the reader's code. A flight is a chain of TEXTs
1, 2, 3, … with each number within 0.6 m of the previous one. For each flight, the script counted the stair lines next
to the chain and compared that count with the step numbers. 42 distinct flights were found in 16 of the 24 drafts.

| riser lines − step numbers | flights |
|---|---|
| fewer lines than numbers | **0** |
| equal | 18 |
| one more | 15 |
| two or three more | 8 |
| outlier (+12) | 1 |

**What we feared** was that the last riser line is often left out. That did not occur in this corpus.

**What we checked by eye** (three flights, rendered from the files):
- The step number stands on the tread above its riser. This matches the convention.
- The extra lines belong to winders or to the next flight.
- Every step is drawn as a **twin line**: the tread's nosing and, a few cm further up the flight, the riser.

## 2. What that meant for the reader

The synthetic drafts showed none of the three habits below.

**Twin lines.** The reader paired a twin (3 cm apart) as a wall face pair. The median "wall thickness" became 3 units,
unit inference failed, and **the whole draft produced no model**. Now, two runs with the same count and going, offset
by at most 25 % of the going, are read as one flight. The riser is the upper line of each twin, so it is chosen
together with the direction. The audit has its own version of this rule.
`tests/test_merdiven.py::test_nosing_twins_*` covers it at 1 mm, with perturbations, both directions and both
entity orders.

**Number position.** Offices write the step number at one end of the tread or on the walking line. The reader used to
look for it at the tread's centre, so on these drafts **no flight's direction was settled**. Now a number counts
when it lies anywhere on the tread strip between two risers and within the flight's width. If a strip holds a second
number, the tread is not settled and the reader asks a question.

**Stairs are rarely one straight flight.** Most numbered runs continue: winders, or a landing and a second flight.
Taking storey ÷ N for such a run would silently draw wrong riser heights. Two guards now turn these cases into
questions:
- **`merdiven devamı`:** the step number N + 1 stands within two flight widths of the run's end.
- **`merdiven rıht yüksekliği`:** storey ÷ N falls outside 140–220 mm. Entrance steps and split levels are the
  typical cases.

### Before and after, the stair detector on the 24 drafts

| | runs found | in drafts | direction settled | flights continuing (question) | full straight flights |
|---|---|---|---|---|---|
| before (v0.1.0 + G1) | 46 | 2 | 0 | n/a | 0 |
| after | 219 | 18 | 55 | 49 | 6 |

The 219 runs include repeats: the same flight on several sheets, and partial runs inside winder stairs.

The 6 full straight flights have 4 to 11 risers. With a 3.0 m storey, none of them gives a riser between 140 and
220 mm, so all 6 become questions too. Two were checked by eye: a numbered 4-step flight and an 11-riser flight.

**Well outlines (G4, 6 Dec 2026).** The well of a run is the rectangle of its first and last riser. Drafters draw
some riser lines from the other end, and the detector did not orient them, so **25 of the 219 wells** were
zero-area "bowtie" quadrilaterals. On a synthetic case one crashed section generation. The lines of a run are now
oriented one way: 0 of 219 invalid, with the same 219 runs and 55 directions settled. An element whose base is still
invalid is not modelled and becomes a question.

**Net result.** No riser height is guessed on these drafts. Real stairs, though, still come out as questions rather
than as modelled flights. Winders and landings (ROADMAP G1, still open) are the next step.

## Synthetic benchmark, unchanged

The perturbations that exercise the changed line grouping were re-run at n = 300, seed 7. The results are identical
to the published table:

| row | result |
|---|---|
| `line_pairs` | 300 / 300 |
| `broken_walls` | 300 / 300 |
| `clutter` | 300 / 300 |
| `messy` | 300 / 300 |
| `no_layers` | 300 / 300 |
| `jitter_0.5` | 280 / 300 |
