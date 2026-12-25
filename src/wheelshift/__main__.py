"""Command-line interface for Wheelshift."""

import argparse
import json
import sys
import zlib
from dataclasses import asdict
from pathlib import Path
from zipfile import BadZipFile

from .core import Report, compare
from .report import html_report


def _safe(text: str) -> str:
    return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in text)


def render(report: Report) -> str:
    unit = "byte" if abs(report.size_delta) == 1 else "bytes"
    title = f"{report.project}  {report.before} -> {report.after}  ({report.size_delta:+,} {unit})"
    rows = [f"{c.severity.upper():6}  {c.kind:20}  {c.detail}" for c in report.changes]
    return "\n".join(map(_safe, [title, *(rows or ["No tracked changes."])]))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Compare two Python wheels in release order."
    )
    parser.add_argument("before")
    parser.add_argument("after")
    parser.add_argument(
        "--api", action="store_true", help="inspect Python definitions and signatures"
    )
    parser.add_argument(
        "--pin",
        action="append",
        default=[],
        metavar="NAME==VERSION",
        help="check a direct dependency pin (repeatable)",
    )
    parser.add_argument(
        "--html", type=Path, metavar="PATH", help="also save an interactive HTML report"
    )
    parser.add_argument(
        "--json", action="store_true", help="print machine-readable JSON"
    )
    parser.add_argument(
        "--fail-on-review",
        action="store_true",
        help="return 1 if any change needs review",
    )
    args = parser.parse_args(argv)
    try:
        report = compare(args.before, args.after, api=args.api, pins=args.pin)
        if args.html:
            if args.html.exists() and any(
                args.html.samefile(path) for path in (args.before, args.after)
            ):
                raise ValueError("report would overwrite an input wheel")
            args.html.write_text(html_report(report), encoding="utf-8")
    except (OSError, ValueError, BadZipFile, RuntimeError, EOFError, zlib.error) as exc:
        print(f"wheelshift: {_safe(str(exc))}", file=sys.stderr)
        return 2
    print(json.dumps(asdict(report), indent=2) if args.json else render(report))
    return int(args.fail_on_review and report.needs_review)


if __name__ == "__main__":
    sys.exit(main())
