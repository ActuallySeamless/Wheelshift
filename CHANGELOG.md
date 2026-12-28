# Release notes

## Unreleased

- [#14](https://github.com/ActuallySeamless/Wheelshift/issues/14) Reject conflicting `--pin` values for the same normalized name. Equivalent pins such as `my_lib==2` and `My-Lib==2.0` still work. Conflicts now exit with status 2 and report both versions on stderr without emitting a JSON report.

## 0.3.0

- Compare two public releases with `wheelshift compare requests 2.31.0 2.32.3`. Omit the second version for latest or supply a local candidate wheel.
- View stable wheel size history with `wheelshift history requests`.
- Add `--advice` to print next steps for review items.
- Suppress dependency changes caused only by equivalent requirement formatting.
- Python now exports `compare_pypi` and `history`. The two-file CLI remains offline.
- Wheelshift's repository links successful comparisons from pull requests when GitHub provides the associated PR number.

## 0.2.0

Initial PyPI release with local comparisons, API inspection, direct pins, HTML reports and a composite GitHub Action.
