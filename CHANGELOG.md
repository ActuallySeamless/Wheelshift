# Release notes

## 0.3.0

- Compare two public releases with `wheelshift compare requests 2.31.0 2.32.3`. Omit the second version for latest or supply a local candidate wheel.
- View stable wheel size history with `wheelshift history requests`.
- Add `--advice` to print next steps for review items.
- Suppress dependency changes caused only by equivalent requirement formatting.
- Python now exports `compare_pypi` and `history`. The two-file CLI remains offline.
- Wheelshift's repository links successful comparisons from pull requests when GitHub provides the associated PR number.

## 0.2.0

Initial PyPI release with local comparisons, API inspection, direct pins, HTML reports and a composite GitHub Action.
