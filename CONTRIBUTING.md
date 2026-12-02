# Contributing

Thanks for your interest. Issues, bug reports, failing drawings (synthetic or your own, with permission) and
benchmark ideas are very welcome. Open an issue first.

## Pull requests and licensing

This repository is published under the [GNU AGPL-3.0](LICENSE). The maintainer may also offer the code under
other terms, including commercial ones. To keep that possible, **pull requests can only be merged once the
contributor has agreed to a Contributor License Agreement (CLA)**. The CLA grants the maintainer the right to
relicense the contribution. You keep the copyright of your contribution and may use it in any way you like.

Until a CLA process is set up, please open an issue describing the change instead of sending a pull request.

## How changes are judged

The project follows [measure-first development](docs/methodology/measure-first-development.md):

- Every claim of improvement comes with the benchmark or audit numbers, with the same seed and denominator before and after.
- Thresholds are fixed before a run and never relaxed after seeing the result.
- A rejected approach is recorded with its reason and score, so nobody tries it again blind.
- No real project data, client names or identifying building geometry in issues, tests or fixtures.

## Checks a change must pass

CI runs these on every push; run them locally before opening an issue with a proposed change:

```bash
pip install -e .[dev]
ruff check .          # lint, config in pyproject.toml
mypy                  # type check of every package
pytest --cov          # tests; fails under 85 % line coverage
python -m dogrula.benchmark --n 20 --out bench-smoke --strict   # benchmark smoke
```

A change to the reader, the model or the generators also reruns the full benchmark (`--n 300`, seed 7) and reports
the before/after table, as described above.
