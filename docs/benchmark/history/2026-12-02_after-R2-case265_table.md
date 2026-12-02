| perturbation | passed / cases | failure classes | median err (mm) | max err (mm) | median questions | s/case | origin-anchored ¹ |
|---|---|---|---|---|---|---|---|
| `none` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.437 | 300 |
| `units_mm` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.401 | 300 |
| `no_layers` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.408 | 300 |
| `renamed_layers` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.391 | 300 |
| `rot_0.5` | **300 / 300** | — | 0.0883 | 0.1369 | 3.0 | 0.433 | 300 |
| `rot_30` | **300 / 300** | — | 0.0662 | 0.1143 | 3.0 | 0.441 | 300 |
| `jitter_0.1` | **300 / 300** | — | 0.1647 | 0.2868 | 3.0 | 0.246 | 300 |
| `jitter_0.5` | **280 / 300** | over_1mm 20 | 0.728 | 1.3146 | 3.0 | 0.205 | 209 |
| `no_tags` | **300 / 300** | — | 0.0 | 0.0 | 20.0 | 0.217 | 300 |
| `line_pairs` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.455 | 300 |
| `broken_walls` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.522 | 300 |
| `clutter` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.452 | 300 |
| `messy` | **300 / 300** | — | 0.1729 | 0.2852 | 3.0 | 0.532 | 300 |

¹ passed when the model's origin convention (floor-0 wall bbox min) is compared with the truth's instead of aligning the building by one translation; see docs/benchmark/README.md.
