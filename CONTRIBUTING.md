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

Useful first contributions include tests for platform-specific wheels, GUI entry points, and dependency markers. Open an issue to discuss changes to the default review policy.
