# 0002 — Questions instead of guesses

**Status:** accepted

## Context
A draft plan does not state everything a drawing set needs: window sill heights, storey alignment, plinth,
room splits without a partition wall. A pipeline that fills these with plausible defaults produces drawings
that look finished and are wrong in ways nobody notices.

## Decision
Every model field carries `kaynak` (source) and `guven` (confidence: VERIFIED / ESTIMATE / CONFLICT).
Anything not stated becomes a `Soru` (question). If a value is needed to keep drawing, it is entered as a
provisional value marked `GEÇİCİ` and shown in the model and in `QUESTIONS.md`. A declared value
(an architect's decision such as sill height) closes the question.

## Consequences
- An opening without a size tag is **not** modelled. The benchmark's `no_tags` row checks that no opening
  is invented and that exactly one question is raised per missing opening.
- Confidence is visible to the user (the 3D viewer colours elements by confidence).
- Output can carry open questions. That is intended, because a question is cheaper than a wrong drawing.

## Rejected
Silent defaults from an archive median. Measured problem: a median default is indistinguishable from a
reading in the output, so wrong values pass review.
