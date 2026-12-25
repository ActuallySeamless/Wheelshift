# Wheelshift

Compare two Python wheels before shipping a release. Catch missing package data, changed Python requirements, and disappearing CLI commands even when the source tree looks fine.

Python 3.10+ · Zero runtime dependencies · MIT

## Try it locally

From the repository root in a virtual environment, run

```sh
python -m pip install .
python examples/demo.py
wheelshift examples/orchard-1.0-py3-none-any.whl examples/orchard-1.1-py3-none-any.whl
```

The demo builds two tiny local wheels. Wheelshift reads their ZIP directories and selected metadata without extracting or importing the packages.

```text
orchard  1.0 -> 1.1  (-1 byte)
REVIEW  python.changed        >=3.10 -> >=3.11
REVIEW  dependency.added      rich>=13
REVIEW  command.removed       harvest
INFO    file.changed          orchard/__init__.py
REVIEW  file.removed          orchard/py.typed
```

The release is only one byte smaller. The missing marker was empty, so checking archive size alone would miss the loss of type information.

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

Review items include removed files, removed or retargeted console commands, and any change to Python or dependency requirements. Added files, edited files and new commands are informational. A review item may be intentional.

## Python API

```python
from wheelshift import compare

report = compare("previous.whl", "candidate.whl")
if report.needs_review:
    for change in report.changes:
        if change.severity == "review":
            print(change.kind, change.detail)
```

JSON includes `project`, `before`, `after`, `size_delta` and an ordered list of `changes` with severity, kind and detail. Size is the uncompressed payload in bytes, excluding the distribution's metadata directory.

## Scope

- File edits use ZIP size and CRC32. This can miss collisions. Wheelshift does not verify integrity, signatures or RECORD.
- Requirement strings are compared as written. Equivalent formatting changes can trigger review. A changed constraint appears as a removal and an addition.
- Only console scripts, Requires-Python and Requires-Dist are tracked inside the metadata directory. Each metadata file read is limited to 4 MiB.
- Use trusted build artifacts. This tool does not validate every wheel field, inspect Python APIs or guarantee compatibility.

See [CONTRIBUTING.md](CONTRIBUTING.md) for development and testing.
