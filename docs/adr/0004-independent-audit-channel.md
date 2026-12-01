# 0004 — An audit channel that never reads the model

**Status:** accepted

## Context
Checking generated drawings against the model only proves that the pipeline agrees with itself. If the
reader misread a wall, the model, the section and a model-based check all share the same error and
report 100 %.

## Decision
`dogrula/denetim.py` compares two **files**: the raw draft plan and the generated section DXF. On the plan
side it uses the raw polygons crossed by the cut line with no classification, and reads door tags with its own code. On the
section side it uses the cut solids at floor level. Positions must agree at 1 mm. Every convention the audit shares
with the pipeline is listed in its docstring: declared storey heights, envelope-centre storey alignment, `$INSUNITS`.

## Consequences
- Mutation tests prove the channel is alive: a wall moved by 5 mm, or a deleted wall, makes it fail.
- Building the mutation test exposed a real weakness first. A beam above a deleted wall covered the same
  interval, so the audit passed. Sampling at floor level, where a plan cut is, fixed it.
- The audit refuses to guess units. A plan without `$INSUNITS` is reported as skipped, not as passed.

## Rejected
Comparing against the model's own element list. That is cheaper, but it is the self-check described above.
