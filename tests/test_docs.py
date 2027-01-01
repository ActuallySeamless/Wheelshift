"""Offline checks for the browser comparison guide."""

import re
import unittest
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"


class LocalCommandGuideTests(unittest.TestCase):
    def test_local_files_view_has_copyable_placeholder_command(self):
        html = (DOCS / "index.html").read_text(encoding="utf-8")
        block = re.search(r'<div id="localCommand" hidden>(.*?)</div>', html, re.DOTALL)
        self.assertIsNotNone(block)
        body = block[1]
        self.assertIn(
            '<code id="localCli">wheelshift old.whl new.whl --html report.html</code>',
            body,
        )
        self.assertIn('type="button" id="copyLocal"', body)
        self.assertIn('aria-label="Copy the local CLI command"', body)
        self.assertIn('<span id="copyStatus" role="status"></span>', body)
        self.assertIn(
            "selected filenames are never placed in the URL or sent over the network",
            body,
        )
        self.assertNotIn(".files[0].name", body)

    def test_app_shows_command_only_locally_and_copies_the_placeholder_text(self):
        script = (DOCS / "app.mjs").read_text(encoding="utf-8")
        switch = script.split("function switchMode()", 1)[1].split('byId("source")', 1)[
            0
        ]
        self.assertIn('byId("localCommand").hidden=!local;', switch)
        self.assertIn('byId("copyStatus").textContent="";', switch)
        copy = script.split('byId("copyLocal").addEventListener("click"', 1)[1].split(
            "async function localFile", 1
        )[0]
        self.assertIn("const command=code.textContent.trim();", copy)
        self.assertIn("navigator.clipboard.writeText(command)", copy)
        self.assertIn("range.selectNodeContents(code)", copy)
        self.assertNotIn(".files[", copy)
        self.assertNotIn("location.href", script)
        self.assertNotIn("location.search", script)

    def test_css_styles_the_copy_control_with_a_visible_focus_ring(self):
        css = (DOCS / "compare.css").read_text(encoding="utf-8")
        self.assertIn(
            "button:focus-visible{outline:2px solid #006950;outline-offset:2px}", css
        )
        self.assertIn("#copyLocal{padding:7px 12px;font-size:14px}", css)


if __name__ == "__main__":
    unittest.main()
