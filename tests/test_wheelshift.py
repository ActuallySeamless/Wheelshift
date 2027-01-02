import io
import json
import unittest
import warnings
from contextlib import redirect_stderr, redirect_stdout
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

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

    def test_metadata_changes_excluded_from_payload_size_delta(self):
        payload = b"def harvest():\n    return 1\n"
        before = self.folder / "orchard-1.0-py3-none-any.whl"
        after = self.folder / "orchard-1.1-py3-none-any.whl"
        with ZipFile(before, "w", compression=ZIP_STORED) as archive:
            archive.writestr(
                "orchard-1.0.dist-info/METADATA",
                "Metadata-Version: 2.1\nName: orchard\nVersion: 1.0\nSummary: Short\n",
            )
            archive.writestr("orchard/lib.py", payload)
        with ZipFile(after, "w", compression=ZIP_DEFLATED) as archive:
            archive.writestr(
                "orchard-1.1.dist-info/METADATA",
                "Metadata-Version: 2.1\nName: orchard\nVersion: 1.1\n"
                f"Summary: {'Longer untracked summary text ' * 40}\n",
            )
            archive.writestr("orchard-1.1.dist-info/LICENSE", "Apache-2.0\n" * 100)
            archive.writestr("orchard/lib.py", payload)

        report = compare(before, after)
        self.assertEqual(report.size_delta, 0)
        self.assertEqual(report.changes, ())
        self.assertFalse(report.needs_review)

        grown_payload = payload + b"# extra 12!\n"
        with ZipFile(after, "w", compression=ZIP_DEFLATED) as archive:
            archive.writestr(
                "orchard-1.1.dist-info/METADATA",
                "Metadata-Version: 2.1\nName: orchard\nVersion: 1.1\n"
                f"Summary: {'Longer untracked summary text ' * 40}\n",
            )
            archive.writestr("orchard/lib.py", grown_payload)

        control = compare(before, after)
        self.assertEqual(control.size_delta, len(grown_payload) - len(payload))
        self.assertEqual(
            [(c.kind, c.detail) for c in control.changes],
            [("file.changed", "orchard/lib.py")],
        )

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

    def test_gui_commands_tracked_separately(self):
        build(
            self.folder,
            "1",
            commands="orchard = cli:main\nSame = cli:one",
            gui_commands="Orchard = gui:old\norchard = gui:main\nSame = gui:one",
        )
        build(
            self.folder,
            "2",
            commands="orchard = cli:main\nSame = cli:two",
            gui_commands="orchard = gui:new\nSame = gui:one\nViewer = gui:view",
        )
        report = compare(self.old, self.new)
        self.assertEqual(
            [(c.severity, c.kind, c.detail) for c in report.changes],
            [
                ("review", "command.changed", "Same: cli:one -> cli:two"),
                ("review", "gui_command.removed", "Orchard"),
                ("info", "gui_command.added", "Viewer"),
                ("review", "gui_command.changed", "orchard: gui:main -> gui:new"),
            ],
        )
        code, out, err = self.run_cli("--advice")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("gui_command:", out)

    def test_gui_launcher_review_with_same_named_console_command(self):
        command = "orchard = cli:main"
        launcher = "orchard = gui:main"
        for before, after, kind, severity, expected_code in (
            (launcher, "", "gui_command.removed", "review", 1),
            ("", launcher, "gui_command.added", "info", 0),
        ):
            with self.subTest(kind=kind):
                build(self.folder, "1", commands=command, gui_commands=before)
                build(self.folder, "2", commands=command, gui_commands=after)

                code, out, err = self.run_cli("--json", "--fail-on-review")
                self.assertEqual((code, err), (expected_code, ""))
                self.assertEqual(
                    json.loads(out)["changes"],
                    [{"severity": severity, "kind": kind, "detail": "orchard"}],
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

    def test_successful_html_comparison_preserves_input_wheels(self):
        build(self.folder, "1", files={"lib.py": "def harvest(): pass"})
        build(self.folder, "2", files={"lib.py": "def harvest(count): pass"})
        before_bytes = self.old.read_bytes()
        after_bytes = self.new.read_bytes()
        report = self.folder / "report.html"

        code, out, err = self.run_cli("--api", "--json", "--html", str(report))

        self.assertEqual((code, err), (0, ""))
        self.assertEqual(self.old.read_bytes(), before_bytes)
        self.assertEqual(self.new.read_bytes(), after_bytes)
        signature = "lib.py:harvest def() -> def(count)"
        data = json.loads(out)
        self.assertEqual(
            [(c["kind"], c["detail"]) for c in data["changes"]],
            [("api.changed", signature), ("file.changed", "lib.py")],
        )
        html = report.read_text(encoding="utf-8")
        self.assertIn("api.changed", html)
        self.assertIn(escape(signature), html)

    def test_html_cannot_overwrite_input_wheels(self):
        before_bytes = self.old.read_bytes()
        after_bytes = self.new.read_bytes()
        for position, target in (("before", self.old), ("after", self.new)):
            with self.subTest(position=position):
                code, out, err = self.run_cli("--html", str(target))
                self.assertEqual((code, out), (2, ""))
                self.assertIn("wheelshift: report would overwrite an input wheel", err)
                self.assertEqual(self.old.read_bytes(), before_bytes)
                self.assertEqual(self.new.read_bytes(), after_bytes)

    def test_html_cannot_overwrite_input_through_hard_link(self):
        before_bytes = self.old.read_bytes()
        after_bytes = self.new.read_bytes()
        report = self.folder / "report.html"
        try:
            report.hardlink_to(self.new)
        except OSError as exc:
            self.skipTest(f"Cannot create a hard link: {exc}")

        code, out, err = self.run_cli("--html", str(report))
        self.assertEqual((code, out), (2, ""))
        self.assertIn("wheelshift: report would overwrite an input wheel", err)
        self.assertEqual(self.old.read_bytes(), before_bytes)
        self.assertEqual(self.new.read_bytes(), after_bytes)

    def test_non_ascii_payload_paths(self):
        removed = "caf\u00e9/na\u00efve.py"
        added = "\u65e5\u672c\u8a9e/\u30e2\u30b8\u30e5\u30fc\u30eb.py"
        build(self.folder, "1", files={"lib.py": "one", removed: "old"})
        build(self.folder, "2", files={"lib.py": "one", added: "new"})

        html_path = self.folder / "unicode-report.html"
        code, out, err = self.run_cli("--json", "--html", str(html_path))
        self.assertEqual((code, err), (0, ""))

        data = json.loads(out)
        self.assertEqual(
            [(c["kind"], c["detail"]) for c in data["changes"]],
            [("file.removed", removed), ("file.added", added)],
        )
        html = html_path.read_text(encoding="utf-8")
        self.assertIn(removed, html)
        self.assertIn(added, html)

    def test_duplicate_zip_member(self):
        with ZipFile(self.new, "w") as archive:
            archive.writestr(
                "orchard-2.dist-info/METADATA",
                "Metadata-Version: 2.1\nName: orchard\nVersion: 2\n",
            )
            archive.writestr("lib.py", "one")
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                archive.writestr("lib.py", "two")
        with self.assertRaisesRegex(ValueError, "duplicate archive member"):
            compare(self.old, self.new)
        code, out, err = self.run_cli("--json")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("wheelshift: duplicate archive member", err)

    def test_ambiguous_normalized_data_path(self):
        for members in (
            ("orchard-2.data/data/a", ".data/data/a"),
            (".data/data/a", "orchard-2.data/data/a"),
        ):
            with self.subTest(members=members):
                with ZipFile(self.new, "w") as archive:
                    archive.writestr(
                        "orchard-2.dist-info/METADATA",
                        "Metadata-Version: 2.1\nName: orchard\nVersion: 2\n",
                    )
                    archive.writestr(members[0], "one")
                    archive.writestr(members[1], "two")
                with self.assertRaisesRegex(
                    ValueError, r"ambiguous member: \.data/data/a"
                ):
                    compare(self.old, self.new)
                code, out, err = self.run_cli("--json")
                self.assertEqual((code, out), (2, ""))
                self.assertIn("wheelshift: ambiguous member: .data/data/a", err)
