"""Render a compact PR check without posting comments or needing write access."""

import glob
import os
from html import escape
from pathlib import Path

from wheelshift import compare
from wheelshift.report import html_report


def resolve(key: str) -> str:
    paths = glob.glob(os.environ[key])
    if len(paths) != 1:
        raise SystemExit(f"{key} must match exactly one file")
    return paths[0]


if __name__ == "__main__":
    report = compare(
        resolve("WHEELSHIFT_BEFORE"),
        resolve("WHEELSHIFT_AFTER"),
        api=os.environ["WHEELSHIFT_API"].lower() == "true",
    )
    Path("wheelshift.html").write_text(html_report(report), encoding="utf-8")
    count = sum(change.severity == "review" for change in report.changes)
    rows = [f"## Wheelshift · {count} to review · {report.size_delta:+} B", ""]
    for change in sorted(report.changes, key=lambda c: c.severity != "review")[:100]:
        detail = (
            escape(ascii(change.detail[:400])[1:-1])
            .replace("|", "&#124;")
            .replace("`", "&#96;")
        )
        rows.append(f"- **{change.severity}** · {change.kind} · <code>{detail}</code>")
    if len(report.changes) > 100:
        rows.append(
            "Showing the first 100 changes. See wheelshift.html for all changes."
        )
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
        print("\n".join(rows), file=summary)
    if count and os.environ["WHEELSHIFT_FAIL"].lower() == "true":
        raise SystemExit(1)
