# Contributing to Wheelshift

A useful issue includes the Python version, operating system, exact command, expected changes and actual output. Please remove private package names and paths. A minimal example built with `examples/demo.py` is especially helpful.

## Local checks

In an activated Python 3.10+ virtual environment, run these commands from the repository root.

```sh
python -m pip install -e . build ruff
python -m unittest discover -s tests -v
ruff check .
ruff format --check .
python -m build
```

For a new comparison rule, include a test for a real change and one for an unchanged release. Explain how the rule affects exit codes and JSON consumers. Keep examples synthetic and avoid committing wheel binaries.

## Finding work and receiving credit

Browse the [roadmap](ROADMAP.md) and issues marked [good first issue](https://github.com/ActuallySeamless/Wheelshift/labels/good%20first%20issue). Comment on an issue before starting to avoid overlapping work. Open an issue to discuss changes to the default review policy.

Keep authorship on commits and preserve co-author trailers when squashing. The README links to GitHub’s contributor graph. For documentation, examples and reports that lead to a fix, include a link to the originating issue in the release notes.

## Checking a report against the v1 JSON schema

The JSON report format is described by `docs/schemas/report.v1.schema.json`. Wheelshift itself has no runtime dependencies, so validation is optional and only needs a development install of `jsonschema`:

```sh
python -m pip install jsonschema
```

From the repository root, this checks one of the test fixtures against the local schema, then shows the error raised when a change carries a severity the schema does not allow. The fixture file itself is not modified; the invalid value is set on an in-memory copy.

```python
import copy
import json
from pathlib import Path

from jsonschema import Draft202012Validator, ValidationError

schema = json.loads(Path("docs/schemas/report.v1.schema.json").read_text(encoding="utf-8"))
report = json.loads(Path("tests/fixtures/report-changed.json").read_text(encoding="utf-8"))
validator = Draft202012Validator(schema)

validator.validate(report)
print("report-changed.json matches the v1 schema")

invalid = copy.deepcopy(report)
invalid["changes"][0]["severity"] = "critical"
try:
    validator.validate(invalid)
except ValidationError as error:
    print("invalid severity rejected:", error.message)
```















