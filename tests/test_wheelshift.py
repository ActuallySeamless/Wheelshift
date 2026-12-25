import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from examples.demo import build
from wheelshift import compare
from wheelshift.__main__ import main


class WheelTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.old = build(self.folder, "1", files={"lib.py": "one"})
        self.new = build(self.folder, "2", files={"lib.py": "two"})

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main([str(self.old), str(self.new), *args])
        return code, out.getvalue(), err.getvalue()

    def test_same_length_edit(self):
        report = compare(self.old, self.new)
        self.assertEqual(report.size_delta, 0)
        self.assertEqual(report.changes[0].kind, "file.changed")
        self.assertEqual(self.run_cli("--fail-on-review")[0], 0)

    def test_version_noise(self):
        for version in ("1", "2"):
            build(
                self.folder, version, files={f"orchard-{version}.data/data/a": "hello"}
            )
        self.assertFalse(compare(self.old, self.new).changes)
        self.assertIn("No tracked changes", self.run_cli()[1])

    def test_data_and_platform_payloads(self):
        for path in (
            ".data/scripts/harvest",
            ".data/purelib/orchard/tools.py",
            "orchard/_native.cpython-312-x86_64-linux-gnu.so",
        ):
            with self.subTest(path=path):
                for version in ("1", "2"):
                    member = (
                        f"orchard-{version}{path}"
                        if path.startswith(".data/")
                        else path
                    )
                    build(self.folder, version, files={member: "# synthetic payload"})

                self.assertFalse(compare(self.old, self.new).changes)
                build(self.folder, "2", files={})
                report = compare(self.old, self.new)
                self.assertTrue(report.needs_review)
                self.assertEqual(
                    [(c.kind, c.detail) for c in report.changes],
                    [("file.removed", path)],
                )

    def test_review_policy(self):
        build(
            self.folder,
            "2",
            python=">=3.12",
            dependencies=("click",),
            files={"new.py": "a"},
        )
        code, out, err = self.run_cli("--fail-on-review", "--json")
        self.assertEqual((code, err), (1, ""))
        data = json.loads(out)
        self.assertEqual(data["size_delta"], -2)
        self.assertEqual(
            [c["kind"] for c in data["changes"]],
            ["python.changed", "dependency.added", "file.removed", "file.added"],
        )
        self.assertEqual(self.run_cli()[0], 0)
        self.assertIn(
            "dependency.removed", [c.kind for c in compare(self.new, self.old).changes]
        )

    def test_commands_preserve_case(self):
        build(self.folder, "1", commands="A = x:y\na = x:z")
        build(self.folder, "2", commands="a = x:y\nb = x:m")
        self.assertEqual(
            [c.kind for c in compare(self.old, self.new).changes],
            ["command.removed", "command.changed", "command.added"],
        )

    def test_different_projects(self):
        with self.assertRaisesRegex(ValueError, "different projects"):
            compare(self.old, build(self.folder, "3", name="another"))

    def test_invalid_archive(self):
        self.new.write_bytes(b"broken")
        code, out, err = self.run_cli("--json")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("wheelshift:", err)

    def test_missing_metadata(self):
        with ZipFile(self.new, "w") as archive:
            archive.writestr("test.py", "")
        self.assertEqual(self.run_cli()[0], 2)

    def test_missing_file(self):
        self.new.unlink()
        self.assertEqual(self.run_cli()[0], 2)

    def test_terminal_escape(self):
        build(self.folder, "2", files={"a\x1b[31m.py": ""})
        self.assertNotIn("\x1b", self.run_cli()[1])
