# Wheelshift

[![PyPI](https://img.shields.io/pypi/v/wheelshift)](https://pypi.org/project/wheelshift/)
[![Checks](https://github.com/ActuallySeamless/Wheelshift/actions/workflows/ci.yml/badge.svg)](https://github.com/ActuallySeamless/Wheelshift/actions/workflows/ci.yml)

**[Compare in your browser](https://actuallyseamless.github.io/Wheelshift/#try)** · [CLI guide](https://actuallyseamless.github.io/Wheelshift/#start) · [First contribution](https://github.com/ActuallySeamless/Wheelshift/labels/good%20first%20issue)

Compare two PyPI releases or local wheels without installing either package. Find missing files, changed Python requirements and removed commands before upgrading.

Python 3.10+ · MIT · [Documentation](https://actuallyseamless.github.io/Wheelshift/) · [Interactive example](https://actuallyseamless.github.io/Wheelshift/example.html) · [Roadmap](https://github.com/ActuallySeamless/Wheelshift/blob/main/ROADMAP.md)

```sh
python -m pip install --upgrade wheelshift
wheelshift compare requests 2.31.0 2.32.3 --api --advice --html report.html
```

Open the standalone report to filter by severity or search for a particular package, symbol or file.

For example, Requests 2.31.0 → 2.32.3 changes the declared Python minimum from 3.7 to 3.8. Wheelshift reports the change without importing Requests. The browser provides a quick file and metadata comparison. Use the CLI for signature checks, normalized requirements and command changes.

## Compare published wheels

| Goal | Command |
| --- | --- |
| Compare with the latest release | `wheelshift compare requests 2.31.0` |
| Review a local build against PyPI | `wheelshift compare orchard latest dist/orchard-2.0-py3-none-any.whl` |
| Show compressed wheel size over time | `wheelshift history requests --limit 8 --json` |
| Keep both files local | `wheelshift old.whl new.whl --api --pin rich==12` |

Replace the example project and paths with your own. Remote mode sends the package name and requested versions to public PyPI. Local wheels stay on your computer. Both modes support `--json`, `--html` and `--fail-on-review` for comparisons. Use `--advice` for suggested checks in terminal output.

Use `wheelshift compare orchard 1 2 --verbose --json` to see which wheels
were selected. Diagnostics go to stderr; stdout still contains only the
JSON report. For example, with a synthetic `orchard` release:

```text
wheelshift: orchard-1-py3-none-any.whl -> orchard-2-py3-none-any.whl (tag: py3-none-any)
```

For two local wheels, `--verbose` shows just the input filenames. No PyPI
lookup or compatibility selection is needed.

From the repository root, build the demo wheels and save the JSON report and diagnostics separately.

```sh
python examples/demo.py
wheelshift examples/orchard-1.0-py3-none-any.whl examples/orchard-1.1-py3-none-any.whl --verbose --json > report.json 2> diagnostics.log
python -c "import json, sys; print(json.load(sys.stdin)['project'])" < report.json
cat diagnostics.log
```

Here `report.json` contains only the JSON report, so it can be parsed directly, while the `--verbose` diagnostics are saved in `diagnostics.log`. The same split works when piping the report into another tool:

```sh
wheelshift examples/orchard-1.0-py3-none-any.whl examples/orchard-1.1-py3-none-any.whl --verbose --json 2> diagnostics.log | python -m json.tool
```

Avoid `2>&1` in these examples: merging stderr into stdout would mix the diagnostics into the JSON and break parsers.

Wheelshift looks for a shared wheel tag supported by the running interpreter, checks the file size and SHA-256 against PyPI metadata and removes temporary downloads. The limit is 100 MiB per wheel. No source builds are attempted. Explicit versions may inspect a withdrawn file with a warning. History skips prereleases and withdrawn files, tracks one tag and reports compressed downloads, while the comparison reports uncompressed payload changes.

Python callers can use `from wheelshift import compare_pypi, history`, then `compare_pypi("requests", "2.31.0", "2.32.3", api=True)` or `history("requests", limit=5)`.

## Try it locally

From the repository root in a virtual environment, run

```sh
python -m pip install .
python examples/demo.py
wheelshift examples/orchard-1.0-py3-none-any.whl examples/orchard-1.1-py3-none-any.whl --api --pin rich==12
```

The demo builds two tiny local wheels. Wheelshift reads their ZIP directories and selected metadata without extracting or importing the packages.

```text
orchard  1.0 -> 1.1  (+3 bytes)
REVIEW  dependency.conflict   rich==12 does not satisfy >=13
REVIEW  api.changed           orchard/__init__.py:main def() -> def(fruit)
REVIEW  python.changed        >=3.10 -> >=3.11
REVIEW  dependency.added      rich>=13
REVIEW  command.removed       harvest
INFO    file.changed          orchard/__init__.py
REVIEW  file.removed          orchard/py.typed
```

The payload grew by three bytes. The missing marker was empty, so checking archive size alone would miss the loss of type information.

## Use in a release pipeline

Compare the previous release with a candidate built for the same platform and Python target. Pass the older wheel first. Filenames are arbitrary.

```sh
wheelshift previous.whl candidate.whl --json --fail-on-review > report.json
```

| Exit | Meaning |
| --- | --- |
| 0 | Comparison completed and no enabled check failed |
| 1 | At least one review item was found with `--fail-on-review` |
| 2 | Invalid arguments, unreadable input or mismatched projects |

Review items include removed files, removed or retargeted console and GUI entry points, and any change to Python or dependency requirements. Added files, edited files and new console or GUI entry points are informational. A review item may be intentional.

## GitHub Actions

After building both wheels on Ubuntu with Python 3.10+, add this step. Each pattern must match one wheel. The action checks signatures by default, writes a job summary and saves `wheelshift.html` in the working directory.

```yaml
- uses: ActuallySeamless/Wheelshift@v0.4.1
  with:
    before: baseline/dist/*.whl
    after: dist/*.whl
    fail-on-review: 'true'
```

[See Wheelshift's own PR workflow](https://github.com/ActuallySeamless/Wheelshift/blob/main/.github/workflows/review.yml).

## Python API

```python
from wheelshift import compare

report = compare("previous.whl", "candidate.whl", api=True, pins=["rich==12"])
if report.needs_review:
    for change in report.changes:
        if change.severity == "review":
            print(change.kind, change.detail)
```

The [v1 JSON schema](https://actuallyseamless.github.io/Wheelshift/schemas/report.v1.schema.json) covers comparison reports. JSON includes `project`, `before`, `after`, `size_delta` and an ordered list of `changes` with severity, kind and detail. Size is the uncompressed payload in bytes, excluding the distribution's metadata directory.

GUI launchers (`gui_scripts`) are compared too. Run from a repository checkout, this builds two tiny wheels with the same console command whose only difference is the GUI entry point target, then prints the resulting change:

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from examples.demo import build

from wheelshift import compare

with TemporaryDirectory() as tmp:
    before = build(
        Path(tmp),
        "1.0",
        commands="orchard = orchard.cli:main",
        gui_commands="orchard-gui = orchard.gui:main",
    )
    after = build(
        Path(tmp),
        "1.1",
        commands="orchard = orchard.cli:main",
        gui_commands="orchard-gui = orchard.app:main",
    )
    report = compare(before, after)

for change in report.changes:
    print(change.severity, change.kind, change.detail)
```

The retargeted launcher produces a `gui_command.changed` review item. A changed console command would produce `command.changed` instead. Because it is a review item, adding `--fail-on-review` to the equivalent CLI comparison exits with status 1, so a release pipeline can stop when a GUI launcher moves.

## Reading the report from PowerShell

After running `python examples/demo.py`, substitute the paths to your demo wheels below. PowerShell can print the project name and filter the JSON report to review items. Quoted paths work with spaces.

```powershell
$before = "C:\My Builds\orchard-1.0-py3-none-any.whl"
$after = "C:\My Builds\orchard-1.1-py3-none-any.whl"
$report = wheelshift "$before" "$after" --json | ConvertFrom-Json
$report.project
$report.changes | Where-Object { $_.severity -eq "review" } | Format-Table kind, detail -AutoSize
```

This lists only the review items, one row per change. If you also pass `--fail-on-review`, check `$LASTEXITCODE` afterwards: `1` means review items were found, not that the JSON was invalid.

## Saving the report when the CI gate fails

In a job with read-only `contents` permission, add the following steps after building the baseline and candidate wheels. The action writes `wheelshift.html` before it exits with status 1 for review findings, but a later workflow step does not run after a failed step unless you ask for it. Add an upload step with `if: always()` so the report is still saved as a workflow artifact when the gate fails:

```yaml
- uses: ActuallySeamless/Wheelshift@v0.4.1
  with:
    before: baseline/dist/*.whl
    after: dist/*.whl
    fail-on-review: 'true'
- name: Save the comparison report
  if: always()
  uses: actions/upload-artifact@v7
  with:
    name: wheelshift-report
    path: wheelshift.html
    if-no-files-found: warn
```

`if-no-files-found: warn` covers the other failure mode: if an input wheel is missing or a pattern matches nothing, the comparison never runs and no report is written. The upload step then warns instead of failing and masking the original input error, while the job still fails for the real reason. Downloading the `wheelshift-report` artifact needs no write access, so the job can keep read-only `permissions`.

## Scope

- File edits use ZIP size and CRC32. This can miss collisions. Wheelshift does not verify integrity, signatures or `RECORD`.
- Dependencies are compared as parsed requirements where possible. Unparseable lines fall back to text comparison. A changed constraint appears as a removal and an addition.
- Only console scripts, GUI scripts (`gui_scripts`), `Requires-Python` and `Requires-Dist` are tracked inside the metadata directory. Each metadata file read is limited to 4 MiB.
- Repeat `--pin name==version` to test direct candidate requirements against concrete versions for the running interpreter without extras. Unlisted packages are ignored. This does not resolve transitive dependencies.
- `--api` flags removed public definitions and changed parameter lists in Python source. Some changes are compatible. The next release also checks for removed re-exports when both modules declare a statically readable `__all__` list or tuple. Dynamic export lists, decorators, dynamic attributes and compiled extensions remain outside its scope. Unparseable or oversized modules trigger review (2 MiB per module, 32 MiB per wheel).
- Use trusted build artifacts. This tool does not validate every wheel field or guarantee compatibility.

## Contributors

See the [contributors list](https://github.com/ActuallySeamless/Wheelshift/graphs/contributors) for credit and the [contribution guide](https://github.com/ActuallySeamless/Wheelshift/blob/main/CONTRIBUTING.md) to get started. Browse [open tasks](https://github.com/ActuallySeamless/Wheelshift/labels/help%20wanted).
