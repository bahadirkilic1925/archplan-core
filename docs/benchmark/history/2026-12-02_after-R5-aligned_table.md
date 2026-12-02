| perturbation | passed / cases | failure classes | median err (mm) | max err (mm) | median questions | s/case | origin-anchored ¹ |
|---|---|---|---|---|---|---|---|
| `none` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.234 | 300 |
| `units_mm` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.216 | 300 |
| `no_layers` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.225 | 300 |
| `renamed_layers` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.219 | 300 |
| `rot_0.5` | **300 / 300** | — | 0.0883 | 0.1369 | 3.0 | 0.237 | 300 |
| `rot_30` | **300 / 300** | — | 0.0662 | 0.1143 | 3.0 | 0.242 | 300 |
| `jitter_0.1` | **300 / 300** | — | 0.1647 | 0.2868 | 3.0 | 0.226 | 300 |
| `jitter_0.5` | **280 / 300** | over_1mm 20 | 0.728 | 1.3146 | 3.0 | 0.232 | 209 |
| `no_tags` | **300 / 300** | — | 0.0 | 0.0 | 20.0 | 0.191 | 300 |
| `line_pairs` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.25 | 300 |
| `broken_walls` | **299 / 300** | element_count 1 | 0.0 | 0.0 | 3.0 | 0.278 | 299 |
| `clutter` | **300 / 300** | — | 0.0 | 0.0 | 3.0 | 0.269 | 300 |
| `messy` | **300 / 300** | — | 0.1729 | 0.2852 | 3.0 | 0.302 | 300 |

¹ passed when the model's origin convention (floor-0 wall bbox min) is compared with the truth's instead of aligning the building by one translation; see docs/benchmark/README.md.
