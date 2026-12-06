| perturbation | passed / cases | failure classes | median err (mm) | max err (mm) | median questions | s/case | origin-anchored ¹ |
|---|---|---|---|---|---|---|---|
| `none` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.223 | 300 |
| `units_mm` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.2 | 300 |
| `no_layers` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.415 | 300 |
| `renamed_layers` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.501 | 300 |
| `rot_0.5` | **300 / 300** | — | 0.0985 | 0.1923 | 3.0 | 0.546 | 300 |
| `rot_30` | **300 / 300** | — | 0.0666 | 0.153 | 3.0 | 0.538 | 300 |
| `jitter_0.1` | **300 / 300** | — | 0.1647 | 0.2868 | 3.0 | 0.513 | 300 |
| `jitter_0.5` | **280 / 300** | over_1mm 20 | 0.728 | 1.3146 | 3.0 | 0.617 | 209 |
| `no_tags` | **300 / 300** | — | 0.0 | 0.0 | 20.0 | 0.843 | 300 |
| `line_pairs` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.542 | 300 |
| `broken_walls` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.644 | 300 |
| `clutter` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.564 | 300 |
| `messy` | **300 / 300** | — | 0.1728 | 0.2852 | 3.0 | 0.5 | 300 |

¹ passed when the model's origin convention (floor-0 wall bbox min) is compared with the truth's instead of aligning the building by one translation; see docs/benchmark/README.md.
