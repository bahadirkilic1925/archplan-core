# 0003 — Drawings are generated only from the model

**Status:** accepted

## Context
It is tempting to let a section generator peek at the raw DXF ("the wall is right there"). Each shortcut
creates a second, inconsistent source of truth, and fixes in the reader no longer reach the drawings.

## Decision
`turet/` (sections, elevations, roof plan) and the IFC export read **only** the building model. Only
`algi/` reads DXF. The roof comes from a straight-skeleton construction on the model's outline, not from a drawn roof.

## Consequences
- All drawings are consistent with each other by construction, and one reader fix improves every output.
- Metamorphic tests are possible: translate or rotate the model and every output must move by exactly that transform.
- The independent audit (ADR 0004) is meaningful, because generation and audit have disjoint inputs.

## Rejected
Hybrid generation (model + raw DXF fallback). It is quicker for single cases, but makes errors untraceable.
