# Door/window tags on real drafts: the synthetic form was the rare one

The reader and the audits find an opening's height (and, on walls drawn as lines or cut at openings, the opening
itself) from a nearby tag. The synthetic drafts write that tag as `K1 90/210`: type, a space, width/height in cm.
Reader and audits share that grammar (see [audits](audits.md)), so neither can tell whether real drafts use it.
We measured it on real drafts.

**Corpus.** The same 24 real draft floor plans from one architectural practice as in
[stairs on real drafts](stairs-real-drafts.md). They are not published; only the counts below are. Measured on
6 December 2026, over every TEXT and MTEXT entity.

## What the drafts write

A *typed tag* here is one to three letters with an optional number, then width/height in cm (20–400), either in
brackets or after a space. This is the grammar of the private product's reader, which measured it earlier on a
larger archive.

| | tags | drafts |
|---|---|---|
| typed tags | **1,093** | |
| written `TYPE(W/H)`, e.g. `K3(100/210)` | 1,040 | |
| written `TYPE W/H`, e.g. `K1 90/210` (the synthetic form) | 53 | |
| read by the reader before this change | **15** | 2 |

By type prefix:

| prefix | tags | drafts | what it is |
|---|---|---|---|
| K | 989 | 19 | door |
| F | 21 | 1 | glazed door/window; the tag does not say which |
| P | 15 | 2 | window |
| SZ | 35 | 1 | footing, same form |
| PZ | 32 | 1 | shear wall, same form (e.g. 25 cm thick × storey height) |
| PB | 1 | 1 | shear wall, same form |

Bare sizes such as `30/60` are more common still (2,259 texts). In this practice's drafts they are **column** sizes,
not openings (the private product measured this on 51 drafts).

## What changed

- Reader and audits read both forms, with `/`, `x` or `×` as the separator. Typed tags read: **15 → 1,025**. The
  other 68 are the structural families, left out on purpose.
- Only K, P and F are door/window tags. It is a whitelist: a family the code does not know is never taken for an
  opening, so `PZ1(25/268)` next to a door does not give that door a height of 268 cm.
- An F tag gives the opening's size. Whether it is a door or a window is a question (`doğrama cinsi`); it is modelled
  as an opening marked GEÇİCİ.
- A bare `W/H` is still not a tag.

On the synthetic drafts nothing changes: the same draft with every tag rewritten to `TYPE(W/H)` gives the same
model and the same questions, and every audit passes on it (`tests/test_dograma_etiketi.py`). Undoing the change in
the reader, in `dogrula/ham_plan.py` or in `dogrula/denetim.py` each fails a test there.

## What this does not measure yet

How often a tag's written width disagrees with the drawn opening (the reader raises a CONFLICT then) needs the reader to
find the openings in a real draft. On the first real draft we tried, the whole reader ran 16 minutes and produced no
storey: it could not infer the drawing unit. Reading whole real drafts is roadmap item R8.
