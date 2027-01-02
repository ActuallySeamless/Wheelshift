import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

from examples.demo import build
from wheelshift import compare
from wheelshift.__main__ import main
from wheelshift.report import html_report


class AnalysisTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def inspect(self, old, new):
        a = build(self.folder, "1", files={"app.py": old})
        b = build(self.folder, "2", files={"app.py": new})
        return [c for c in compare(a, b, api=True).changes if c.kind.startswith("api.")]

    def test_removed_method(self):
        changes = self.inspect("class Box:\n def pop(self): pass", "class Box: pass")
        self.assertEqual(changes[0].detail, "app.py:Box.pop")

    def test_argument(self):
        self.assertEqual(
            self.inspect("def run(): pass", "def run(x): pass")[0].kind, "api.changed"
        )

    def test_async(self):
        self.assertTrue(self.inspect("def run(): pass", "async def run(): pass"))

    def test_private(self):
        self.assertFalse(self.inspect("def _run(): pass", ""))

    def test_body_ignored(self):
        self.assertFalse(self.inspect("def run(): return 1", "def run(): return 2"))

    def test_syntax(self):
        self.assertEqual(
            [c.kind for c in self.inspect("def run(): pass", "def ?")], ["api.skipped"]
        )

    def test_no_execution(self):
        self.assertFalse(self.inspect("raise Exception()", ""))

    def test_all_reexports_list_and_tuple(self):
        for old_all, new_all in (
            ('__all__ = ["helper", "keep"]', '__all__ = ["keep"]'),
            ('__all__ = ("helper", "keep")', '__all__ = ("keep",)'),
            (
                '__all__: list[str] = ["helper", "keep"]',
                '__all__: list[str] = ["keep"]',
            ),
        ):
            with self.subTest(old_all=old_all):
                old = f"from ._impl import helper, keep\n{old_all}\n"
                new = f"from ._impl import helper, keep\n{new_all}\n"
                changes = self.inspect(old, new)
                self.assertEqual(
                    [(c.kind, c.detail) for c in changes],
                    [("api.removed", "app.py:helper")],
                )

    def test_all_removed_name_reported_once_with_or_without_definition(self):
        old = 'def run(): pass\n__all__ = ["run"]\n'
        kept_def = "def run(): pass\n__all__ = []\n"
        dropped_def = "__all__ = []\n"
        for new in (kept_def, dropped_def):
            with self.subTest(new=new):
                changes = self.inspect(old, new)
                self.assertEqual(
                    [(c.kind, c.detail) for c in changes],
                    [("api.removed", "app.py:run")],
                )

    def test_all_dynamic_expression_not_executed(self):
        old = "__all__ = [name for name in [raise_boom()]]\n"
        new = "__all__ = build_exports()\n"
        self.assertEqual(self.inspect(old, new), [])

    def test_all_skips_export_comparison_when_new_all_is_dynamic(self):
        old = 'from helper import run\n__all__ = ["run"]\n'
        cases = (
            'from helper import run\n__all__ = list(("run",))\n',
            'from helper import run\n__all__ = []\n__all__.append("run")\n',
            'from helper import run\n__all__ = []\nif True:\n    __all__ = ["run"]\n',
        )
        for new in cases:
            with self.subTest(new=new):
                self.assertEqual(self.inspect(old, new), [])

    def test_all_dynamic_new_still_reports_removed_definition(self):
        old = 'def run(): pass\n__all__ = ["run"]\n'
        new = '__all__ = list(("run",))\n'
        changes = self.inspect(old, new)
        self.assertEqual(
            [(c.kind, c.detail) for c in changes],
            [("api.removed", "app.py:run")],
        )

    def test_constructor(self):
        self.assertTrue(
            self.inspect("class A:\n def __init__(self): pass", "class A: pass")
        )

    def test_pins(self):
        path = build(
            self.folder, "1", dependencies=("My-Lib>=2,<4", "other>=7; extra == 'dev'")
        )
        self.assertFalse(
            compare(path, path, pins=["my_lib==3", "other==1"]).needs_review
        )
        self.assertEqual(
            compare(path, path, pins=["my_lib==4"]).changes[0].kind,
            "dependency.conflict",
        )

    def test_direct_url_pin_diagnostics(self):
        path = build(
            self.folder,
            "1",
            dependencies=(
                "My-Tool @ https://example.org/my_tool-1.2.0-py3-none-any.whl",
                "Optional-Tool @ https://example.org/opt-1.0.whl ; extra == 'dev'",
            ),
        )
        matched = compare(path, path, pins=["my_tool==1.2.0"])
        self.assertTrue(matched.needs_review)
        self.assertEqual(
            [(c.severity, c.kind, c.detail) for c in matched.changes],
            [
                (
                    "review",
                    "dependency.conflict",
                    "My-Tool uses a direct URL, cannot verify 1.2.0",
                )
            ],
        )
        self.assertEqual(compare(path, path, pins=["unrelated==1.0"]).changes, ())
        self.assertEqual(compare(path, path, pins=["optional-tool==1.0"]).changes, ())

    def test_equivalent_pins(self):
        path = build(self.folder, "1", dependencies=("My-Lib>=2",))
        args = [
            str(path),
            str(path),
            "--json",
            "--pin",
            "my_lib==2",
            "--pin",
            "MY.Lib==2.0",
        ]
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(args), 0)
        self.assertEqual(json.loads(output.getvalue())["changes"], [])

    def test_conflicting_pins(self):
        path = build(self.folder, "1", dependencies=("My-Lib>=2",))
        pins = ["my_lib==2.1", "MY.Lib==3.5"]
        with self.assertRaises(ValueError):
            compare(path, path, pins=pins)
        args = [str(path), str(path), "--json", "--pin", pins[1], "--pin", pins[0]]
        with (
            redirect_stdout(io.StringIO()) as output,
            redirect_stderr(io.StringIO()) as error,
        ):
            self.assertEqual(main(args), 2)
        self.assertEqual(output.getvalue(), "")
        for detail in ("my-lib", "2.1", "3.5"):
            self.assertIn(detail, error.getvalue())

    def test_bad_pin(self):
        path = build(self.folder, "1")
        with self.assertRaises(ValueError):
            compare(path, path, pins=["lib>=2"])

    def test_equivalent_requirements(self):
        old = build(self.folder, "1", dependencies=("requests (<3,>=2)",))
        new = build(self.folder, "2", dependencies=("requests>=2,<3",))
        self.assertFalse(compare(old, new).needs_review)

    def test_html_escape(self):
        old = build(self.folder, "1")
        new = build(self.folder, "2", files={"<script>evil()": "test"})
        output = html_report(compare(old, new))
        self.assertIn("&lt;script&gt;evil()", output)
        self.assertNotIn("<script>evil()", output)

    def test_html_cli(self):
        old = build(self.folder, "1")
        new = build(self.folder, "2", dependencies=("rich>=13",))
        output = self.folder / "report.html"
        with redirect_stdout(io.StringIO()):
            code = main(
                [
                    str(old),
                    str(new),
                    "--pin",
                    "rich==12",
                    "--html",
                    str(output),
                    "--fail-on-review",
                ]
            )
        self.assertEqual(code, 1)
        self.assertIn("dependency.conflict", output.read_text(encoding="utf-8"))

    def test_html_report_without_changes(self):
        wheel = build(self.folder, "1")
        output = html_report(compare(wheel, wheel))
        self.assertIn('<footer aria-live="polite">0 of 0 changes shown.', output)
        self.assertIn("No changes detected between these wheels.", output)
        self.assertNotIn("No changes match the filters.", output)

    def test_html_report_with_filtered_changes(self):
        old = build(self.folder, "1", files={"lib.py": "one"})
        new = build(self.folder, "2", files={"lib.py": "two"})
        output = html_report(compare(old, new))
        self.assertIn('<footer aria-live="polite">1 of 1 changes shown.', output)
        self.assertNotIn("No changes detected between these wheels.", output)
        self.assertIn("No changes match the filters. Choose Reset filters", output)

    def test_html_report_reset_control_and_focus(self):
        old = build(self.folder, "1")
        new = build(self.folder, "2", dependencies=("rich>=13",))
        output = html_report(compare(old, new))
        self.assertIn(
            '<button type="button" id="reset" aria-label="Reset search and severity filters">Reset filters</button>',
            output,
        )
        self.assertIn(":focus-visible", output)
        self.assertIn(
            "reset.onclick=()=>{query.value='';level.value='';filter();query.focus();};",
            output,
        )
