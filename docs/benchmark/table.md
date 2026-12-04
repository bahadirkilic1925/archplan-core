| perturbation | passed / cases | failure classes | median err (mm) | max err (mm) | median questions | s/case | origin-anchored ¹ |
|---|---|---|---|---|---|---|---|
| `none` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.518 | 300 |
| `units_mm` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.506 | 300 |
| `no_layers` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.37 | 300 |
| `renamed_layers` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.203 | 300 |
| `rot_0.5` | **300 / 300** | — | 0.0985 | 0.1923 | 3.0 | 0.216 | 300 |
| `rot_30` | **300 / 300** | — | 0.0666 | 0.153 | 3.0 | 0.218 | 300 |
| `jitter_0.1` | **300 / 300** | — | 0.1647 | 0.2868 | 3.0 | 0.218 | 300 |
| `jitter_0.5` | **280 / 300** | over_1mm 20 | 0.728 | 1.3146 | 3.0 | 0.232 | 209 |
| `no_tags` | **300 / 300** | — | 0.0 | 0.0 | 20.0 | 0.18 | 300 |
| `line_pairs` | **292 / 300** | over_1mm 8 | 0.0 | 300.0 | 3.0 | 0.231 | 292 |
| `broken_walls` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.239 | 300 |
| `clutter` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.304 | 300 |
| `messy` | **297 / 300** | over_1mm 3 | 0.1736 | 250.0097 | 3.0 | 0.329 | 297 |

¹ passed when the model's origin convention (floor-0 wall bbox min) is compared with the truth's instead of aligning the building by one translation; see docs/benchmark/README.md.
