# Architect Decisions vs. Derived Facts

When a system generates sections, elevations and roof plans from a floor plan,
it needs a handful of production parameters that the plan alone does not
contain: roof type, storey height, eaves width, plinth height. The obvious
place to find them is the office's finished drawing set. That is legitimate for
some values and self-deception for others. If a value that the generator is
supposed to *compute* is instead *read from the finished answer*, every
comparison against that answer stops measuring correctness and starts
measuring how faithfully the answer was copied. This document describes how to
separate the two classes, which channels to read decisions from, how to bound
and cross-check them, and the circularity traps that make a score look good
while carrying no information.

It assumes that sheet separation and DXF reading follow the project's reading
discipline (input/answer separation, text channels, reconciliation labels and
the circularity rule). This document decides *what* may be read, and what
must not be.

---

## 1. The basic split: DECISION vs DERIVED

| Class | Definition | Reading it from a finished project |
|---|---|---|
| **DECISION** (the architect's input) | Cannot be derived from the plan; it must be stated or read from the project | **Legitimate** — this is exactly what a parameter is |
| **DERIVED** (the generator's job) | Computed from the plan and the parameters; it is your own output | **Self-deception** — if you read it from the answer you can no longer measure the generator (circular) |

| Parameter | Class | Note |
|---|---|---|
| Roof type (gable / hipped / mono-pitch / flat terrace / mixed) | DECISION | the plan alone does not say |
| Roof pitch (% or degrees) | DECISION | slope arrow or text; if absent, ask the user |
| Storey height (per storey) | DECISION | visible in the section but not derivable from the plan |
| Eaves width | DECISION | expected ≈ 0 for a flat terrace roof |
| Plinth height (±0.00 relative to natural ground / pavement) | DECISION | section + site plan levels |
| Parapet height (flat terrace roof) | DECISION | |
| Number of storeys | DERIVED (from the input) | counted from the variety of floor-plan *titles* in the input, not from the number of drawing cells |
| Wall positions / thicknesses | DERIVED | the plan input itself |
| Opening (door/window) positions and sizes | DERIVED | plan + labels |
| Level chain (sequence of floor levels) | DERIVED | *computed* from plinth + storey heights × storey count; *not read* from the office section |
| Ridge / hip geometry | DERIVED | from outline + roof type + pitch |

**Rule.** Feeding a DERIVED value read from the office's answer sheet into
production downgrades every comparison row involving that value from
*correctness* to *fidelity* (SADAKAT). A derived value read from the answer may
be used only on the *comparison* side, as the office reference.

---

## 2. Reading DECISION parameters through several channels

| Parameter | Channel A (text) | Channel B (geometry) | Channel C |
|---|---|---|---|
| Roof type | words such as HIPPED / GABLE / TERRACE, a pitch `%` text | ridge count + presence of hips; flat-terrace signature = *no* slope lines + parapet *present* | roof-sheet class signatures |
| Roof pitch | `% 33` / `33°` next to the slope arrow | measured slope of the roof line in the section | ridge height / half-span ratio |
| Storey height | consecutive floor-level differences in the section | measured distance between slab lines | DIMENSION entity value |
| Eaves | an "eaves" label or dimension | offset between roof-plan outline and outer wall line | eaves projection in the section |
| Plinth | "plinth", its abbreviation, or ±0.00 context | ±0.00 vs natural-ground line in the section | site-plan levels |
| Parapet | a "parapet" label | slab vs parapet top in the terrace section | parapet line on the roof plan |

The reconciliation labels are the same as in the reading discipline:
verified (DOĞRULANDI), fidelity (SADAKAT), conflict (ÇELİŞKİ), estimate
(TAHMİN), not found (BULUNAMADI).

### Reading from the section is legitimate — but it changes the label

Storey height and plinth height can often only be read from the *section*,
i.e. from the answer sheet. Because they are DECISION parameters, that is
legitimate. But when a section generated with these parameters is compared
with the office section, the affected rows now measure **fidelity**, not
correctness — both sides came from the same source. A correctness claim can
only be made when the parameter comes from an independent source (a user
declaration, the project data sheet, a separate document). The report must
state this split explicitly; hiding it reproduces a known failure in which 11
of 31 archive projects turned out to be circular.

### Label propagation (measured)

Every output produced with a DECISION parameter read from the answer has its
comparison row downgraded to fidelity as well; the label does not stay on the
parameter, it *propagates* to the outputs. If storey height was read from the
office section, the level-chain comparison built with that height no longer
measures correctness either.

Measurement: 11 of 31 projects had this loop, and 10 of those 11 "matched". An
independent channel (stair risers counted on the plan) existed in only 9
projects, of which 7 matched — so a correctness claim could be made only for
those 9. The report traces propagation explicitly: which rows fell to fidelity
because of which parameter, one by one.

### Tautology: a parameter can eat its own metric (measured)

If a parameter is read from the very quantity the metric compares, the row is
not even fidelity — it is a **tautology** with zero information:

```
eaves := (office roof edge − office section span) / 2
⇒ our edge = building + (office roof edge − office section span)
⇒ when building ≈ office section span, our edge ≡ office roof edge
```

In the per-axis variant one project showed exactly 0 cm difference. That is
not a success; it is the metric receiving its own answer as input. The scalar
variant gave no signal, the vector variant produced a tautology: the
"roof edge" metric *cannot* be the test of this parameter.

> Before reading a DECISION parameter from the answer, ask: is it being read
> from *inside* the quantity that the resulting output is compared against?
> If yes, that metric cannot evaluate the parameter; the parameter's test
> must be set up on a *different* metric (here: eaves can only be tested once
> a separate "building line vs office section span" metric exists). Such rows
> are labelled TAUTOLOGY — below fidelity.

**A DECISION parameter that is not found is never auto-filled.** Inventing a
default is forbidden: ask the user and record the answer with its source.

---

## 3. Plausible ranges and conflict tests

Ranges are bounds measured or calibrated on the archive. An out-of-range value
is **not rejected**; it is flagged and the user is asked. If confirmed, the
range is widened in the ranges file — ranges are learned too.

| Parameter | Initial range | Conflict test |
|---|---|---|
| Storey height | 2.40 – 3.70 m (from the archive) | are consecutive level differences consistent with each other; does storey count × height ≈ total building height |
| Eaves | flat terrace ≈ 0; hipped/gable: 0.53 – 1.50 m (office-internal channel, n = 7, median ≈ 0.95) | cross-check against roof type; if the architect declared a *range*, it cannot be reduced to a single constant (see below) |
| Building edge | 3.5 – 43.4 m (from the archive) | if the drawing cell exceeds this, the fault is not the parameter but *extraction* (one sheet swallowing another) |
| Roof pitch | 20 % – 45 % (assumption; calibrate) | does the pitch measured in the section agree with the text |
| Plinth | 0 – 1.5 m (assumption; calibrate) | is the site-plan level consistent with the section's ±0.00 |
| Parapet | 0.9 – 1.2 m (assumption; calibrate) | a parapet parameter is *meaningless* for non-terrace roof types — if present, suspect the roof type |

### No median defaults (measured)

If the archive distribution of a DECISION parameter does not cluster on one
value (eaves: 0.00–1.03 m, median 0.19), making the median a fixed default
merely replaces one invention with another. The parameter stays *not found*
and the user is asked. A non-clustering distribution is not bad news: it is
archive evidence that the parameter truly belongs to the DECISION class.

### Calibrate ranges with their channel recorded (measured — correction)

The earlier eaves range in this table (0–1.1 m, median 0.19) came from a
*contaminated* channel: `(office roof edge − OUR plan reading) / 2` — and our
plan reading was broken on some projects (in one case the building came out as
1.76 × 0.81 m). The range was set by our own error, not by the quantity being
measured. Re-measured through an *office-internal* channel
(`(office roof edge − the office's OWN section span) / 2`, both sides from the
office drawing): 0.53 · 0.60 · 0.60 · 0.93 · 0.95 · 1.29 · 1.50 — median ≈ 0.95,
n = 7 (partial sections and 3 references that failed the physical-consistency
test were excluded). The production constant of 0.50 sits at the very
*bottom* of the observed distribution, and the architect's own declaration is
also a range ("0.5 is the general standard, may be anywhere from 0.5 to 1").

> (a) Every range in the ranges file is recorded together with the channel it
> was measured through and whether that channel is independent of our own
> production. A range from a contaminated channel does not count as
> "calibrated" until it is corrected.
>
> (b) If the architect declared a *range* for a parameter (not a single
> value), production may not silently reduce it to one constant: either ask
> per project, or write "lower end of range chosen" into the output notes.
> Silently picking the lower end is another form of the median-default ban.

### The default's *source* must be visible too (measured — revised)

The first diagnosis was "the pipeline silently uses 0.50". Measurement
corrected this: 0.50 came from the architect's own questionnaire answer
(confidence: architect-approved; "0.5 is the general standard, may be 0.5–1"),
and the archive median (0.19, n = 12) had been tried as a source and
explicitly rejected — so eaves was *not* circular, the median ban had been
applied. What was missing was visibility of the source in the output:

| Measured | Ratio |
|---|---|
| fixed 0.50 used in the project | 28/28 |
| VALUE written in the notes file ("eaves 0.50 m") | 27/27 |
| SOURCE written in the notes file (config file / architect approval / questionnaire item) | **0/27** |
| a per-project override path for eaves in the project config | **0/31** |

The reader sees 0.50 but cannot see that it is a *changeable* architect
decision — the parameter is "half-silent". Worse, its confidence record lived
in two places in two different states: the section config had been upgraded to
architect-approved, while the questionnaire generator still printed "NO BASIS
— pure estimate" (1 of 1 stale record).

> If a DECISION parameter has a default in code, the output notes carry the
> VALUE and the SOURCE together (which file, which confidence, which date),
> and a per-project override path stays open. Writing only the value is not
> enough: a parameter whose source is invisible is indistinguishable, to the
> reader, from a measured constant. If the same parameter's confidence is
> kept in several places (catalogue + questionnaire generator), bind them to a
> *single* source, otherwise one goes stale and the report contradicts
> itself. A default whose source is written *nowhere* (fully silent) is an
> estimate (TAHMİN) and, by the propagation rule of §2, drags all its rows
> down to estimate. Diagnostic hint: if the output shows an exact pattern such
> as `input + 2 × constant`, look for a silent default.

If a conflict test fails, consider two hypotheses in order: (1) a reading
error — go through the reading discipline's failure checklist; (2) a genuine
quirk of the project — show it to the user and get confirmation.

---

## 4. Output format: the parameter card

Each parameter is reported with these fields:

```
{name, value, unit,
 form: SCALAR | PER-AXIS | PER-STOREY,        ← not assumed; MEASURED (below)
 class: DECISION | DERIVED,
 source_channels: [...],
 label: VERIFIED | FIDELITY | CONFLICT | ESTIMATE | NOT_FOUND,
 correctness_use: INDEPENDENT | FIDELITY,     ← binds the comparison report
 range_status: inside | outside(flagged)}
```

The parameter set sent to production consists only of DECISION-class values.
If a DERIVED value has entered the set, that is a design error and the set is
rejected. The FIDELITY mark does not stay on the card: it is carried onto the
comparison rows of every output produced with that parameter (§2 propagation).

### The parameter's *form* is measured too (measured)

The card may not implicitly assume SCALAR — that assumption corrupts even a
correctly measured value. In the field, "read eaves per project from the
office section" was tried with the user's approval (coverage 10/30, within
plausible range 7/30). Because the roof edge was exactly
`building + 2 × eaves` in 23/23 projects, the effect could be measured
algebraically (denominator 13):

| current fixed 0.50 | per-project SCALAR eaves | PER-AXIS eaves |
|---|---|---|
| 4/13 | 4/13 | 4/13 |

Zero gain; moreover the output changed in 6 projects and 3 of them *regressed*
(20→30 · 490→690 · 75→161 cm). Root cause: eaves are *anisotropic* — in 3 of
the 5 projects measurable on both axes, the axes differ
(0.30/0.60 · 0.56/0.24 · 0.95/1.20). A single number puts a correctly measured
value on the wrong edge; a per-axis application, in turn, trips over the fact
that the mapping between elevation letters and axes is not fixed.

> Before a parameter goes into production, its FORM is measured: single
> value, per axis/edge, or per storey? Criterion: if the same project allows
> it to be read in several places, report the *spread* between readings; if
> the spread exceeds measurement noise, the parameter is NOT scalar, and
> applying it as a scalar produces errors even when the value itself was
> measured correctly.

---

## 5. No composite metrics — the DECISION/DERIVED split applies to metrics too

The split in §1 is about inputs; the same split is mandatory when designing
metrics. A metric that compares a fully DERIVED value is *composite* and
carries no information on its own: it measures several things at once and
does not say which one failed.

Field case: the "roof edge" metric compared a 100 % derived value
(building line ⊕ eaves). The sentence "roof edge matched in 5/30" was
measuring two things at once. Decomposed, the picture changed completely
(denominator 30):

| Outcome | Count |
|---|---|
| did not match | 9 |
| no office outline | 8 |
| matched | 5 |
| no generated outline | 3 |
| reference invalid | 3 |
| could not be processed | 2 |

> If a metric compares a fully DERIVED value, reduce it to the lowest
> *independent* values in its chain: measure the components as separate rows
> (roof edge → building line as one row, eaves as another), and report the
> composite row only *after* its components, inheriting their labels. Failure
> classes use the reading discipline's standard set, including
> "reference invalid" (the reference fails a physical-impossibility test).

---

## 6. Recording (knowledge base)

The knowledge store can be shared with the reading discipline:

```jsonc
// ranges file — range calibration, with CHANNEL and independence recorded
{"general": {
   "storey_height": {"range": [2.40, 3.70], "channel": "section level differences",
                     "independent": true},
   "eaves": {"range": [0.53, 1.50], "n": 7, "median": 0.95,
             "channel": "(office roof edge − office section span)/2",
             "independent": true,
             "note": "terrace ≈ 0; the old 0–1.1 range came from a CONTAMINATED channel"},
   "building_edge": {"range": [3.5, 43.4], "channel": "plan reading",
                     "independent": true}},
 "officeX": {"storey_height": {"range": [2.60, 3.10]}}}

// parameter-sources file — WHERE an office writes its decision parameters
{"officeX": {"roof_pitch": "% text on the roof plan, next to the slope arrow",
             "plinth": "in the section, with the plinth abbreviation",
             "storey_height": "level chain along the right edge of the section"}}
```

The workflow matches the reading discipline: unknown → ask with a reasoned
estimate → record on confirmation → find it without asking on the next
project. As the parameter-sources file fills up, parameter extraction drops
to a single pass per office.
