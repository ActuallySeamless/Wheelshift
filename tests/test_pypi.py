import hashlib
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from examples.demo import build
from wheelshift import compare_pypi, history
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
