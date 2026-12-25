# Wheelshift roadmap

## Shipped in 0.2.0

- Report potentially breaking Python definition changes and check direct dependency pins.
- Generate a standalone searchable report and a GitHub Actions summary.

## Next comparisons

- Detect GUI entry points separately from console commands.
- Compare wheel compatibility tags across releases.
- Inspect type stubs when runtime Python source is absent.
- Compare source distributions with built wheels to detect missing package data. Explore path mapping for src layouts before enabling this by default.

## Reporting and coverage

- Document pinned dependency checks with multiple environment markers.
- Improve HTML results for narrow screens and large change sets.

These are proposals. [Discuss a use case](https://github.com/ActuallySeamless/Wheelshift/issues) before changing the default review policy.
