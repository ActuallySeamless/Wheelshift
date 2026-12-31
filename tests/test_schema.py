import json
import unittest
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

from examples.demo import build
from wheelshift import compare

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = ROOT / "docs" / "schemas" / "report.v1.schema.json"
FIXTURES = ROOT / "tests" / "fixtures"


def _resolve_ref(root: dict, ref: str) -> dict:
    if not ref.startswith("#/"):
        raise AssertionError(f"Unsupported $ref: {ref}")
    node = root
    for part in ref[2:].split("/"):
        node = node[part]
    return node


def validate(
    instance: object, schema: dict, root: dict | None = None, path: str = "$"
) -> list[str]:
    """Minimal stdlib JSON Schema validator covering the keywords used in report.v1.schema.json."""
    root = schema if root is None else root
    if "$ref" in schema:
        schema = _resolve_ref(root, schema["$ref"])
    errors: list[str] = []
    expected = schema.get("type")
    if expected == "object":
        if not isinstance(instance, dict):
            return [f"{path}: expected object"]
        for key in schema.get("required", ()):
            if key not in instance:
                errors.append(f"{path}: missing required key {key!r}")
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            for key in instance:
                if key not in props:
                    errors.append(f"{path}: unexpected property {key!r}")
        for key, value in instance.items():
            if key in props:
                errors.extend(validate(value, props[key], root, f"{path}.{key}"))
    elif expected == "array":
        if not isinstance(instance, list):
            return [f"{path}: expected array"]
        item_schema = schema.get("items")
        if item_schema is not None:
            for index, item in enumerate(instance):
                errors.extend(validate(item, item_schema, root, f"{path}[{index}]"))
    elif expected == "string":
        if not isinstance(instance, str):
            return [f"{path}: expected string"]
        if "minLength" in schema and len(instance) < schema["minLength"]:
            errors.append(f"{path}: string shorter than {schema['minLength']}")
    elif expected == "integer" and (
        isinstance(instance, bool) or not isinstance(instance, int)
    ):
        return [f"{path}: expected integer"]
    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: {instance!r} not in {schema['enum']!r}")
    return errors


class SchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))

    def test_unchanged_and_changed_fixtures_match_schema(self):
        for name in ("report-unchanged.json", "report-changed.json"):
            with self.subTest(fixture=name):
                data = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
                self.assertEqual(validate(data, self.schema), [])

    def test_live_compare_output_matches_fixtures_and_schema(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            before = build(
                folder,
                "1.0",
                commands="harvest = orchard:main",
                files={
                    "orchard/__init__.py": "def main(): print('apple')\n",
                    "orchard/py.typed": "",
                },
            )
            after = build(
                folder,
                "1.1",
                python=">=3.11",
                dependencies=("rich>=13",),
                files={"orchard/__init__.py": "def main(fruit): print(fruit)\n"},
            )
            unchanged = json.loads(json.dumps(asdict(compare(before, before))))
            changed = json.loads(
                json.dumps(asdict(compare(before, after, api=True, pins=["rich==12"])))
            )
        self.assertEqual(validate(unchanged, self.schema), [])
        self.assertEqual(validate(changed, self.schema), [])
        self.assertEqual(
            unchanged,
            json.loads(
                (FIXTURES / "report-unchanged.json").read_text(encoding="utf-8")
            ),
        )
        self.assertEqual(
            changed,
            json.loads((FIXTURES / "report-changed.json").read_text(encoding="utf-8")),
        )

    def test_gui_changes_match_schema(self):
        with TemporaryDirectory() as tmp:
            old = build(Path(tmp), "1", gui_commands="old = app:main\nedit = app:edit")
            new = build(Path(tmp), "2", gui_commands="new = app:main\nedit = app:open")
            data = json.loads(json.dumps(asdict(compare(old, new))))
        self.assertEqual(len(data["changes"]), 3)
        self.assertEqual(validate(data, self.schema), [])

    def test_schema_rejects_invalid_payloads(self):
        valid = json.loads(
            (FIXTURES / "report-unchanged.json").read_text(encoding="utf-8")
        )
        bad_cases = [
            {**valid, "extra": True},
            {k: v for k, v in valid.items() if k != "size_delta"},
            {**valid, "size_delta": True},
            {
                **valid,
                "changes": [{"severity": "warn", "kind": "file.added", "detail": "a"}],
            },
            {
                **valid,
                "changes": [
                    {"severity": "info", "kind": "unknown.kind", "detail": "a"}
                ],
            },
        ]
        for payload in bad_cases:
            with self.subTest(payload=payload):
                self.assertTrue(validate(payload, self.schema))
