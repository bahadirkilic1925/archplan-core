# Measure-First Development

This document describes the discipline used to develop every pipeline in this
project: parsers, classifiers, generators and the metric sets that judge them.
It exists to solve one specific problem. Without a measurement you cannot
improve anything; with a *wrong* measurement you make things worse and never
notice. In practice, most of the low percentages discovered during a night of
work turned out to live in the metric, not in the product.

The method is domain-independent. Its application to architectural DXF
reading (multi-channel reading, the physical-impossibility test for reference
drawings) is covered in the DXF-reading methodology.

---

## 1. Every number needs a denominator

- A number without a denominator is not a metric. "8 passed" is not allowed;
  **"8/12 (panel)"** is required. A bare percentage is not allowed either: the
  report must show whether 67% means 8/12 or 67/100.
- The *choice* of denominator is reported too: which cases are included and
  which are excluded, and why. A silently shrinking denominator is the
  cheapest way to fake an improvement.
- Two runs can be compared only if their denominators are identical. If the
  denominator changed, re-run the old version on the new denominator first.

## 2. "n = 1 is not a rule"

- A single case produces a *hypothesis*, never a rule. A rule is written only
  after the behaviour repeats on the panel (several independent cases).
- If behaviour derived from a single case has to enter the code, it enters
  with a label:

  ```python
  # HYPOTHESIS (n=1, source: project X) — awaiting panel validation
  ```

  When it passes the panel the label is dropped; if it fails, it moves to the
  tried-and-rejected record (Section 3).
- The rule is symmetric: a single failure does not justify throwing away an
  architecture either. It first goes through the instrument-or-product triage
  (Section 7).

## 3. Rejected attempts are written into the code

The only guarantee against walking into the same dead end twice is that the
dead end is recorded. Every rejected approach lives in the code and in the
knowledge base, with its reason, its panel score and its date:

```python
# TRIED-AND-REJECTED (DENENDİ-ELENDİ) (YYYY-MM-DD): HATCH-first strategy for outlines.
#   Panel: 3/12 (winner, LINE-chain: 8/12). Evidence: panel_<date>.json
#   If retried, it must pass the panel first.
```

- A rejection without a reason and a score does not count as a record —
  "I didn't like it" comes back later as "maybe we should try…".
- Where to record: at the top of the relevant function (local decision) and
  in the knowledge base (cross-project decision). If the two disagree, the
  knowledge base wins.

## 4. Panel first, archive second

Hypotheses are **not** tested on the full data set. (Measured cost before
this was learned: every hypothesis was a ~1 hour run over 39 cases.)

**The panel** is 10–15 cases containing both passing and failing examples,
with known hard cases included on purpose. It is versioned and kept fixed so
that runs stay comparable; if the panel changes, earlier results are invalid.

The loop:

1. hypothesis →
2. test on the panel within minutes →
3. validate only the winner on the full archive →
4. write the result into the knowledge base.

A panel score is not an archive score; they are separate columns in every
report. If a panel winner falls on the archive, that is a finding: the panel
is not representative and must be updated.

### The panel's own input is tested

The panel tool is itself subject to the "is the data there?" check
(Section 7, step 3). For every case, check that the input **exists** and is
**fresh**. A case with no output, or stale output, does **not** enter the
denominator; it is reported separately as *pending*.

> Measured: the panel reported 7/13. Two cases had no output folder at all and
> were silently being counted as failures — the honest score was 7/11. Scoring
> a panel on stale input is the easiest way to mistake a metric defect for a
> product defect.

### The panel metric is exactly the archive metric

The panel is narrower only in its **case set**, never in its **metric**: same
axes, same thresholds, same denominator rule.

> Measured: panel v1 scored the roof edge on one axis only. One case was a pass
> on the panel (width 11.00 vs 10.80) but off by 415 cm on the archive — the
> error was on the other axis (length 9.00 vs 5.85). The panel had been used
> that very night to eliminate hypotheses while being blind to the defect being
> measured. Once fixed, the honest baseline went from 7/11 to 4/12. A panel
> score with a narrowed metric is not a measurement; it is a report of the
> metric's own blind spot.

### Input checks do not stop at "exists and fresh"

Two further input errors slipped through that check:

- **Expectation-drift test.** Every expected value is re-read from its source
  and compared with what the panel has stored. In one case the expectation
  (9.45) belonged to a *different* project; because the case was pending it
  never entered the score and sat there as a silent bomb.
- **NOT FOUND ≠ NOT MEASURABLE.** "Case not found" (a name or path error) and
  "case not measurable" (no output produced) are reported separately.
  Measured: in two cases a folder-name mismatch was disguised as "pending —
  no output"; once fixed the denominator went from 10 to 12 and both cases
  failed. A naming error must never look like a measurement result.

## 5. The plateau method for choosing thresholds and parameters

No threshold is chosen by intuition. It is swept, and a **plateau** is sought.

Measured example (12-case panel, clustering threshold):

| 3 m | 4 m | 5 m | 5.5 m | 6 m | 7 m | 9 m |
|---|---|---|---|---|---|---|
| 4/12 | 6/12 | 8/12 | 8/12 | 8/12 | 7/12 | 7/12 |

The 5–6 m plateau gives the same 8 cases, so its middle (5.5 m) is chosen.
Conditions:

- **Drop on both sides.** Performance must fall on both sides of the winning
  region. A one-sided drop means you have found a *boundary*, not an optimum —
  widen the sweep range.
- **Same set, not just same count.** The set of passing cases must stay the
  same across the plateau. If different sets produce the same score, the
  plateau is fake.
- **Same score, different set = a trade-off. What to do:** choose neither.
  Continuing to tune the parameter during a trade-off is wasted time; the root
  cause is in another layer (Section 6). The right move is to isolate the cases
  where the two rules *disagree* and look for an independent third channel
  there, or to change the metric so that it reports a range or a CONFLICT
  (ÇELİŞKİ) instead of a single value.
  Measured: three ring-selection rules all scored 7/11 with different sets —
  all three were rejected.
- **"Fragment / invalid" thresholds are relative, not absolute.** An absolute
  threshold such as "anything under 2.00 m is a partial sheet" protects small
  cases and is blind on large ones.
  Measured: on a 22.6 m building the sections were read as 5.25 m and 5.31 m;
  they passed the threshold, yet both were fragments, the channel was counted
  as "alive" and produced the wrong class. Write fragment thresholds as a
  *ratio* of the measured size (e.g. "a section span smaller than 60% of the
  outline it is compared with is a fragment") and sweep that ratio with the
  plateau method.
- **Sweep trap (Python).** In `def f(x, threshold=CONSTANT)` the default is
  bound when `def` executes; changing the module constant later does **not**
  change the threshold. Always pass parameters **at the call site**. If three
  different values give exactly the same result, suspect the measurement rig
  before the threshold.

## 6. The rule of three: when to abandon a hypothesis class

Measured case: in one night, five variants were tried in the same layer
(intersection/splitting logic) and all were rejected — moving the stamp
location (5/17 → 3/16), blind splitting (7/12 → 6/12), splitting conditioned
on separate titles (6/12), empty-strip splitting (zero gain, and it also
deleted the office's section levels), inner/outer ring selection (7/11, a
trade-off). The root cause was in a completely different layer: changing the
clustering threshold from 9.0 to 5.5 m won in a *single* move.

> **Rule of three:** if three variants in the same layer have been rejected,
> STOP. The root cause is not in that layer. Move one layer up or down
> (data generation ↔ extraction/reading ↔ metric) and do a *single* parameter
> sweep there (Section 5). Generating more variants means searching along the
> wrong axis of the search space.

- Every rejected variant is recorded in the Section 3 format. The *third*
  rejection in the same layer gets a `LAYER SUSPECT` note, so the next reader
  changes layers rather than variants.

**Second-round validation.** The rule of three stopped a line of work for the
first time. In the "outline reading" layer the rejections were: inner/outer
ring selection (7/11, trade-off), a parapet channel, and layer merging
(1/12 vs 2/12). At the third, variant generation was dropped and the layer was
changed (reading → validity of the metric). A single move in that layer
produced the finding that *the reference itself must also be tested* (the
physical-impossibility test for reference drawings).

## 7. Instrument or product?

When a score is low, go through these steps in order **before** blaming the
product:

1. **Is "our" side actually being measured?** If a column shows the same value
   across many cases, it is not measuring anything. (Measured: a constant
   column across 21 cases; a comparison that looked like 1.9% was really 100%.)
2. **Is the sweep effective?** Does changing the threshold change the result?
   The default-argument trap in Section 5 is the first suspect.
3. **Is the data there?** Before blaming the reader, verify with an
   independent method that the input was extracted completely and correctly.
   Partial agreement (one dimension matches, the other is cut short) is the
   signature of missing data.
4. **Is the metric's scope too narrow?** Look at the failing cases *by hand*.
   If a legitimate sub-type falls outside the metric (measured: looking for
   hips and ridges on a flat terrace roof), the defect is in the metric; widen
   its scope and do not blame the product.
5. **Label, then give a percentage.** Every failure gets one class from
   `{PRODUCT, METRIC, EXTRACTION/DATA, SCOPE}`. A raw percentage on its own is
   misleading.

### The referee (third) channel is tested too

Before a referee channel is used to refute the product, it is tested on a set
of **known-correct** cases, and its coverage is reported with a denominator.

> Measured: a section-span channel confirmed one case exactly. When rolled out
> to the archive, the channel itself turned out to be broken on another case
> (it claimed a 22.82 m section while the building is 9.50 × 16.80 m and the
> metric holds within 65 cm on that project). Used unquestioned, it would have
> flagged a passing project as "building wrong".

When three channels disagree, the outlier is the one that disagrees with the
*other two*. The assumption "the new channel is always right" is forbidden.

## 8. Circularity: independence lives in the input, not in the code

- Agreement between two channels or two measurements is **not** verification.
  Trace each side's data source to the root: `value ← file ← produced by whom?`
- If the source is shared, the row is **not deleted** but relabelled: it
  measures *fidelity* (round-trip consistency), not *accuracy*. Report column:
  `ACCURACY | FIDELITY | OUT-OF-SCOPE`. The label **propagates** to every
  output row derived from the shared source.
- Measured: 11 of 31 cases came from a hidden loop in which "our" value was
  also read from the other side's data, and "17 match" was being reported.
- What may legitimately be read from the other side is domain knowledge. For
  architectural DXF this is the distinction between the architect's
  **decisions** (roof type, storey height, eaves, plinth — legitimately read
  from the project) and **derived** information (wall positions, openings,
  level chain — reading them from the answer is self-deception), covered in the
  architect-parameter methodology.

## 9. "Green is a function of its coverage"

This is a *coverage-conservation* rule, in the same family as round-trip and
conservation checks.

**Case.** 38 files were moved into new folders. The regression suite reported
**26/26 green**. When the product pipeline was run by hand, it **crashed**:
the moved files located the repository root via `parent.parent`, which had
shifted by one level. Because the tests called the generator modules
*directly*, the pipeline's own entry point had never run; paths resolved from
the root were outside coverage.

The green was not wrong — it was **incomplete**. It measured what it measured
correctly; it said nothing about what it did not measure, and it did not say
that either.

### Three rules

1. **Every green result is reported with its coverage.**
   Not `28/28`, but `28/28 (coverage: X tests; known out-of-scope: …)`.
   A percentage without its coverage belongs to the same class as a percentage
   without its denominator.

2. **Unit green and end-to-end green are separate cells.**
   The product's main entry point (run end to end on at least one real
   project) gets **its own row** in the regression suite. Tests that call
   modules one by one do not replace it — the *whole* call graph is exercised
   only when run from the entry point. If it is expensive it may be skippable,
   but it must **visibly report "skipped"**; a test that silently drops out is
   worse than no test at all.

3. **When you add a test, prove that it bites.**
   Writing the new check is not enough: deliberately introduce the defect it
   is meant to catch, watch the test fail, then revert. A check that has never
   been seen to bite is decoration, not a check.

### Sibling trap (seen twice on the same day)

If a measurement takes its expectation from **the product's own source**, the
result is not verification but **fidelity / tautology**, and must be labelled
as such (Section 8). On the same day: (a) an elevation's vertical measurement
was fed from the generator's own vertical construction — once fixed it reached
100% and was *immediately* labelled "internal"; (b) two records gave different
numbers for roof IoU, and one of them was a ceiling measurement that searched
for the **best alignment** within ±3 m. Neither was a "wrong number"; both were
**wrongly named numbers**.

## 10. Minimum reporting standard — exit checklist

- [ ] Every row has numerator/denominator and states panel or archive.
- [ ] Panel inputs were checked to exist and be fresh; stale/missing cases were
      removed from the denominator and reported as pending (Section 4).
- [ ] The panel metric is the **same computation** as the archive metric
      (axes/thresholds/denominator); the panel is narrower only in its case set
      (Section 4).
- [ ] Panel expectations were re-read from their source (drift test); NOT FOUND
      and NOT MEASURABLE were reported separately (Section 4).
- [ ] Every row is labelled ACCURACY / FIDELITY / OUT-OF-SCOPE (source traced).
- [ ] The referee (third) channel was tested on a known-correct set; its
      coverage is reported with a denominator (Section 7).
- [ ] Every failure is classified as {PRODUCT, METRIC, EXTRACTION/DATA, SCOPE}.
- [ ] Every chosen threshold comes from a plateau that drops on both sides and
      keeps the same case set.
- [ ] Fragment/incomplete thresholds are ratios, not absolutes, and were swept
      with the plateau method (Section 5).
- [ ] For equal-scoring rules the case **sets** were compared; if it is a
      trade-off, both were rejected (Section 5).
- [ ] At most two variants rejected in the same layer; at the third, the layer
      was changed (Section 6).
- [ ] Behaviour derived from n = 1 is labelled HYPOTHESIS; rejected attempts
      are recorded with reason + score + date.
- [ ] The panel is fixed and versioned; if the denominator changed, old runs
      were repeated.
- [ ] Every green number is written with its coverage; the end-to-end row is a
      separate cell (Section 9).
- [ ] Every newly added check was **proven** to bite by deliberately producing
      the defect (Section 9).
- [ ] No row that takes its expectation from the product's own source carries
      an ACCURACY label (Sections 8, 9).
