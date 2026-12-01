# Parallel Diagnosis with AI Agents

AI agents can speed up root-cause analysis a great deal, but they share one
weakness: they come back with confident summaries that you cannot check
directly. An agent that says "the cause is X in 9 of 11 cases" sounds the same
whether it measured carefully or guessed. Without discipline, parallel agents
produce plausible stories quickly, not findings.

This document sets out how we run **parallel, read-only diagnosis agents**:
what to parallelise and what not to, how to split the work, what every agent
brief must contain, when to accept an agent's report, and how to keep agent
output from using up the main working context. The measurement rules
(denominators, "n=1 is not a rule", the hypothesis/measurement split) come
from our measurement-driven development discipline.

## Core principle

**Agents diagnose. Repairs happen serially, in the main line of work (the
single-writer principle).** An agent report is raw measurement. It does not
count as a finding until it has passed the acceptance filter (see
[Accepting an agent report](#4-accepting-an-agent-report)).

### Why it pays off

In serial work, each hypothesis cost a full pipeline run of about an hour.
When three read-only diagnosis agents ran in parallel, all three returned root
causes that would not have turned up one at a time. It was the largest single
efficiency gain of one night's work:

- **Missing roof drawings in 9 projects split into two causes:** in 5 the
  office had genuinely not drawn the sheet, and in 4 the extraction step had
  failed to find it. In 3 of those projects, the test's *answer* had leaked
  into the generator's *input*.
- **A storey-height metric was circular in 11 projects:** it compared the
  office's drawing with the office's own drawing.
- **A section-title pattern missed 3 files** because titles were written as
  `AA KESİTİ` instead of `A-A KESİTİ` ("Section A-A").

## 1. What to parallelise and what not to

| Parallelise | Do not parallelise |
|---|---|
| Read-only diagnosis and root-cause tracing | Jobs that modify the same file |
| Classification (sorting cases into classes) | Fixes with sequential dependencies |
| Archive scans and inventory extraction | Runners that write to a shared state or progress file |
| Measuring the same question across different cases | Repair-and-verify chains (single writer) |

What the right-hand column costs when ignored: two runners wrote to the same
progress file and progress was **lost**. Work that has write access is never
parallelised. A diagnosis agent's mandate is read-only.

## 2. Splitting the work: by failure class, not by metric

Split diagnosis **by failure class, not by metric**. Three splits that worked
well in practice:

- **(a) Classify the failures.** "Sort the cases where metric X fails into
  four classes": *generation defect*, *metric defect*, *extraction defect*,
  *no data*.
- **(b) Tell absent from not found.** "For the cases where metric Y could not
  be measured, separate 'genuinely absent' from 'we failed to find it'."
  In practice, 9 missing roof sheets turned out to be 5 never drawn and 4 not
  found.
- **(c) Trace a value to its source.** "Follow value Z back to its source:
  value ← file ← the side that produced it." This is how circular metrics are
  found.

**Bad split:** one agent for metric 1, another for metric 2. A single root
cause usually breaks several metrics, so the agents each find the same cause
on their own and the context is wasted.

## 3. The agent brief: mandatory fields and template

A brief has five mandatory fields. If any field is missing, the brief is not
sent.

```
TASK: <one sentence: which failure class, which question>

MANDATE: READ-ONLY. Do not modify, create or delete any file. Do not commit.
  Do not write to any shared state or progress file.

MEASUREMENT DISCIPLINE:
  - Every claim has a DENOMINATOR (x/n form).
  - n=1 is not a rule. Do not generalise from a single case; call it a
    "hypothesis".
  - Keep estimates SEPARATE from measurements. If you are not sure, write
    "not measured".

ENTRY POINTS: <file paths, function names, a sample code fragment, one known
  example case. The agent must know where to start looking.>

OUTPUT FORMAT (mandatory; no other format is accepted):
  case_name | class | measured_value | one-sentence reason (evidence: path:line)
  ... exactly ONE line per case ...
  AT THE END: class counts (A: x/n, B: y/n, ...) plus ONE measured sentence
  about the root cause.

BUDGET: at most 40 lines in total. No file dumps; evidence is given as
  path:line references. If you would exceed the budget, pick the most
  informative cases and summarise the rest as "+k cases in the same class".
```

## 4. Accepting an agent report

An agent report is not correct just because it was returned. To accept it,
**all three** conditions must hold:

1. **Denominator.** Does every number have a denominator? A line without one
   is discarded, not reported.
2. **Independent verification.** Could at least one finding be confirmed by
   an independent method? Example: an agent diagnosed that a drawing sheet had
   been cut off during extraction. We confirmed this independently by
   measuring the length of the connected edge chain (10.66 × 4.85 m), which
   showed the typical signature of a partial match.
3. **Able to say "not measured".** If a report never says "not measured", be
   suspicious. A report that claims to have measured everything has not
   noticed what it left out.

Agents can be wrong **in both directions.** In one case an agent rightly
corrected an older measurement by pointing out that it belonged to a
superseded metric, but it could just as easily have been the other way round.
Accepted findings go into the main record as **measurements**. Rejected ones
go in with a **hypothesis** label. The two are never mixed.

## 5. Context economy

- **Agent output enters the main context and never leaves it.** Long dumps
  are the most expensive waste. Writing "keep it short" in the brief is **not
  enough**; it failed in practice. You have to impose the output format and a
  line budget (the template in §3).
- **One line per case plus class counts at the end** is almost always enough
  for diagnosis. If you need more detail, send a targeted second agent for
  that **one** case instead of asking every agent for depth.
- **The task split sets the number of agents** (§2): one agent per failure
  class. Sending two agents to the same question is valuable when it is a
  deliberate contradiction test. If it happens by accident, it wastes context.

## 6. Exit checklist

- [ ] No work with write access was parallelised; repairs ran serially in the
      main line
- [ ] Tasks were split by failure **class**, not by metric
- [ ] Every brief had all five mandatory fields (mandate, measurement
      discipline, entry points, output format, budget)
- [ ] Every agent report passed the three acceptance criteria; those that did
      not are labelled as hypotheses
- [ ] At least one agent finding was confirmed by an independent method
- [ ] Accepted findings were written to the main record or knowledge base with
      their denominator and source
