# 0001 — Geometry decides, names only hint

**Status:** accepted

## Context
Architectural DXF deliveries name the same thing in many ways: `DUVAR`, `DUV`, `WALL`, `A-WALL`, `0`,
a misspelled roof layer, or one layer for walls and slabs together. Layer names also drift inside one office over the years.
A reader that classifies by name works on the drawings it was tuned on and fails silently on the next office.

## Decision
Entities are classified by shape and topology only. Walls are elongated bodies, openings lie inside walls,
columns are compact and column-sized, and sheet frames contain walls in two directions. The drawing unit is inferred from wall thickness.
Text is a prior: it names rooms, gives floor numbers and door/window sizes. It never removes geometry.

## Consequences
- A test moves every entity to layer `0` and requires an identical model (`tests/test_dxf_okuyucu.py`).
- Name information is still allowed on the *evaluation* side (to build ground truth), never on the detection side.
- Harder cases (line-pair walls, blocks) need geometric detectors rather than a lookup table. That costs
  more up front and is the roadmap.

## Rejected
A layer-name dictionary with fuzzy matching. It is fast to write, but it only memorises the training offices and gives no
signal when it is wrong.
