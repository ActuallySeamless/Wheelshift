# Release notes

## 0.4.1

- Standalone HTML reports now explain whether a comparison found no changes or filters hid every result. Reset filters to see the full list again.
- Copy a local CLI command from the [browser guide](https://actuallyseamless.github.io/Wheelshift/#try). The command uses placeholders to keep your filenames private.
- Try the new examples for GUI launchers, PowerShell, separate diagnostic logs and JSON schema validation. The guide also explains why payload size and download size can differ.
- Expanded tests cover history selection, pagination, input preservation, hard links and local filenames containing spaces.

Thanks to [Wareeday](https://github.com/ActuallySeamless/Wheelshift/pull/31), [Hongchen11](https://github.com/ActuallySeamless/Wheelshift/pull/54), [Michelle632](https://github.com/ActuallySeamless/Wheelshift/pull/53), [jamalstingray](https://github.com/ActuallySeamless/Wheelshift/pull/56), [4onv](https://github.com/ActuallySeamless/Wheelshift/pull/64) and [wuqi296441342](https://github.com/ActuallySeamless/Wheelshift/pull/67) for the contributions in this release.

## 0.4.0

- Review GUI launcher changes separately from console commands. Removed or retargeted GUI launchers trigger review. New ones are informational.
- Validate comparison output with the [v1 JSON schema](https://actuallyseamless.github.io/Wheelshift/schemas/report.v1.schema.json). Consumers with a fixed list of change kinds should allow `gui_command.added`, `gui_command.changed` and `gui_command.removed`.
- Browse more than 300 changes with pagination and reset search and severity filters in standalone HTML reports.
- Find [wheel tag troubleshooting](https://actuallyseamless.github.io/Wheelshift/troubleshooting.html) and a Windows PowerShell example in the guide.
- Expand tests for history limits, Unicode filenames and protecting input wheels from accidental overwrites.

- [#25](https://github.com/ActuallySeamless/Wheelshift/issues/25) Show comparison filenames and the shared PyPI wheel tag on stderr with `--verbose`.

Thanks to [MakaBaka67](https://github.com/ActuallySeamless/Wheelshift/pull/32) and [DankOMaster](https://github.com/ActuallySeamless/Wheelshift/pull/42) for contributing to this release.

## 0.3.1

- [#14](https://github.com/ActuallySeamless/Wheelshift/issues/14) Reject conflicting `--pin` values for the same normalized name. Equivalent pins such as `my_lib==2` and `My-Lib==2.0` still work. Conflicts now exit with status 2 and report both versions on stderr without emitting a JSON report.
- [#13](https://github.com/ActuallySeamless/Wheelshift/issues/13) Identify malformed PyPI metadata fields before downloading wheels. Invalid release collections now produce a clear input error in size history.
- [#11](https://github.com/ActuallySeamless/Wheelshift/issues/11) Test duplicate archive members and ambiguous paths in either order.
- [#2](https://github.com/ActuallySeamless/Wheelshift/issues/2) Cover version-only changes and missing scripts, purelib files and platform extensions.

Thanks to [k48561276-a11y](https://github.com/ActuallySeamless/Wheelshift/pull/26), [DankOMaster](https://github.com/ActuallySeamless/Wheelshift/pull/28), [Anshieee](https://github.com/ActuallySeamless/Wheelshift/pull/29) and [piyushkumarr16](https://github.com/ActuallySeamless/Wheelshift/pull/30) for these contributions.

## 0.3.0

- Compare two public releases with `wheelshift compare requests 2.31.0 2.32.3`. Omit the second version for latest or supply a local candidate wheel.
- View stable wheel size history with `wheelshift history requests`.
- Add `--advice` to print next steps for review items.
- Suppress dependency changes caused only by equivalent requirement formatting.
- Python now exports `compare_pypi` and `history`. The two-file CLI remains offline.
- Wheelshift's repository links successful comparisons from pull requests when GitHub provides the associated PR number.

## 0.2.0

Initial PyPI release with local comparisons, API inspection, direct pins, HTML reports and a composite GitHub Action.
