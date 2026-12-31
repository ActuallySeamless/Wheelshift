# Wheelshift roadmap

## Shipped in 0.4.0

- Track GUI entry points separately from console commands.
- Inspect wheel selection with `--verbose` and validate comparison reports against the v1 JSON schema.
- Page through large browser comparisons and reset filters in standalone reports.

## Shipped in 0.3.0

- Compare releases from PyPI or a local candidate against the published baseline.
- Track compressed size by wheel tag and print suggested migration checks.
- Compare local or public universal wheels in the [browser](https://actuallyseamless.github.io/Wheelshift/#try).

## Shipped in 0.2.0

- Report potentially breaking Python definition changes and check direct dependency pins.
- Generate a standalone searchable report and a GitHub Actions summary.

## Next comparisons

- Compare wheel compatibility tags across releases.
- Inspect type stubs when runtime Python source is absent.
- Compare source distributions with built wheels to detect missing package data. Explore path mapping for src layouts before enabling this by default.

## Reporting and coverage

- Document pinned dependency checks with multiple environment markers.
- Improve HTML results for narrow screens and large change sets.

These are proposals. [Discuss a use case](https://github.com/ActuallySeamless/Wheelshift/issues) before changing the default review policy.
