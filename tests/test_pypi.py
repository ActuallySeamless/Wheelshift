import hashlib
import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from examples.demo import build
from wheelshift import compare_pypi, history
from wheelshift.__main__ import main
from wheelshift.pypi import _download, _index, _select


class PyPITests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.releases = {}
        self.files = {}
        for v in ("1", "2", "3rc1"):
            path = build(self.folder, v, files={"fruit.py": "# " + v})
            url = "https://files.pythonhosted.org/" + path.name
            data = path.read_bytes()
            self.files[url] = data
            self.releases[v] = [
                {
                    "filename": path.name,
                    "packagetype": "bdist_wheel",
                    "url": url,
                    "size": len(data),
                    "digests": {"sha256": hashlib.sha256(data).hexdigest()},
                }
            ]
        stub = patch("wheelshift.pypi._fetch", side_effect=self.fetch)
        self.fetcher = stub.start()
        self.addCleanup(stub.stop)

    def fetch(self, url, limit):
        if url in self.files:
            return self.files[url]
        v = url.split("/")[-2]
        if v == "orchard":
            v = "2"
        return json.dumps(
            {
                "info": {"name": "orchard", "version": v},
                "urls": self.releases[v],
                "releases": self.releases,
            }
        ).encode()

    def test_latest(self):
        report = compare_pypi("Orchard", "1")
        self.assertEqual((report.before, report.after), ("1", "2"))
        self.assertEqual(report.changes[0].kind, "file.changed")

    def test_local(self):
        local = self.folder / self.releases["1"][0]["filename"]
        self.assertEqual(compare_pypi("orchard", "latest", str(local)).before, "2")

    def test_history(self):
        self.assertEqual([r["version"] for r in history("orchard")], ["1", "2"])
        self.assertEqual(history("orchard", 1)[0]["version"], "2")

    def test_yanked(self):
        self.releases["2"][0]["yanked"] = True
        with self.assertRaises(ValueError):
            compare_pypi("orchard", "1")
        with self.assertWarns(UserWarning):
            compare_pypi("orchard", "1", "2")
        self.assertEqual(len(history("orchard")), 1)

    def test_bad_name(self):
        with self.assertRaises(ValueError):
            _index("../bad")
        self.fetcher.assert_not_called()

    def test_hash(self):
        self.releases["1"][0]["digests"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            compare_pypi("orchard", "1")

    def test_compare_reports_malformed_index_without_downloading(self):
        cases = [
            ({"urls": None}, "urls"),
            ({"urls": [None]}, "urls[0]"),
            ({"urls": [{**self.releases["1"][0], "digests": {}}]}, "digests.sha256"),
            ({"info": None}, "info"),
        ]
        for overrides, field in cases:
            with self.subTest(field=field):
                payload = {
                    "info": {"name": "orchard", "version": "1"},
                    "urls": self.releases["1"],
                    **overrides,
                }
                self.fetcher.reset_mock()
                self.fetcher.side_effect = None
                self.fetcher.return_value = json.dumps(payload).encode()
                out, err = io.StringIO(), io.StringIO()
                with redirect_stdout(out), redirect_stderr(err):
                    self.assertEqual(main(["compare", "orchard", "1"]), 2)
                self.assertEqual(out.getvalue(), "")
                self.assertIn("invalid PyPI response", err.getvalue())
                self.assertIn(field, err.getvalue())
                self.assertEqual(self.fetcher.call_count, 1)

    def test_history_reports_malformed_release_collection(self):
        self.fetcher.side_effect = None
        self.fetcher.return_value = json.dumps(
            {
                "info": {"name": "orchard", "version": "1"},
                "urls": self.releases["1"],
                "releases": {"1": [None]},
            }
        ).encode()
        err = io.StringIO()
        with redirect_stderr(err), self.assertRaises(SystemExit) as exit_:
            main(["history", "orchard"])
        self.assertEqual(exit_.exception.code, 2)
        self.assertIn("invalid PyPI response", err.getvalue())
        self.assertIn("releases", err.getvalue())

    def test_bad_url(self):
        with self.assertRaises(ValueError):
            _download(
                {"url": "https://files.pythonhosted.org.example.com/a"},
                self.folder / "out",
            )
        self.fetcher.assert_not_called()

    def test_no_wheel(self):
        self.releases["1"][0]["packagetype"] = "sdist"
        with self.assertRaisesRegex(ValueError, "common wheel"):
            _select(_index("orchard", "1"))

    def test_limits(self):
        with self.assertRaises(ValueError):
            history("orchard", 0)
        with self.assertRaises(ValueError):
            _download(
                {"url": "https://files.pythonhosted.org/w", "size": 200000000},
                self.folder / "out",
            )
        self.fetcher.assert_not_called()

    def test_history_cli_json_ordering_and_limit(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(main(["history", "orchard", "--json"]), 0)
        self.assertEqual(err.getvalue(), "")
        rows = json.loads(out.getvalue())
        self.assertEqual([row["version"] for row in rows], ["1", "2"])
        self.assertEqual(
            [row["filename"] for row in rows],
            [self.releases["1"][0]["filename"], self.releases["2"][0]["filename"]],
        )
        self.assertEqual(
            [row["bytes"] for row in rows],
            [self.releases["1"][0]["size"], self.releases["2"][0]["size"]],
        )
        self.assertTrue(all(row["tag"] for row in rows))
        self.assertEqual(self.fetcher.call_count, 1)

        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(main(["history", "orchard", "--limit", "1", "--json"]), 0)
        self.assertEqual(err.getvalue(), "")
        limited = json.loads(out.getvalue())
        self.assertEqual([row["version"] for row in limited], ["2"])
        self.assertEqual(self.fetcher.call_count, 2)

    def test_history_cli_invalid_limits_skip_network(self):
        for bad in ("0", "-1", "51", "abc"):
            with self.subTest(limit=bad):
                self.fetcher.reset_mock()
                out, err = io.StringIO(), io.StringIO()
                with (
                    redirect_stdout(out),
                    redirect_stderr(err),
                    self.assertRaises(SystemExit) as exit_,
                ):
                    main(["history", "orchard", "--limit", bad, "--json"])
                self.assertEqual(exit_.exception.code, 2)
                self.assertEqual(out.getvalue(), "")
                self.assertTrue(err.getvalue())
                self.fetcher.assert_not_called()
