# 0005 — Thresholds and drawing style are data, not code

**Status:** accepted

## Context
Tolerances (outline closing, opening-in-wall overlap, column stacking) and the drawing language (layer names,
pens, text sizes) differ between offices. When they live in code, every new office means code changes,
and calibrated values become indistinguishable from guesses.

## Decision
Every tolerance is read from `kurallar/*.yaml`. Structural defaults (slab thickness, roof pitch, parapet
height) are in `kurallar/yapi.yaml` and enter the model as ESTIMATE with a question. The drawing style is a
catalog (`turet/stil/katalog.yaml`). The one in this repository is neutral and AIA-like, and an office's own
catalog has the same keys. Benchmark thresholds are fixed before a run and stored with the results.

## Consequences
- Office calibration can stay private while the engine is public.
- Tests read layer names from the catalog instead of hard-coding them. Switching to the neutral style
  exposed one test that had passed only because two layers shared a name in the old style.

## Rejected
Constants in modules with comments. They are easy to change, but just as easy to change without measuring.
