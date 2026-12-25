"""Command-line interface for Wheelshift."""

import argparse
import json
import sys
import zlib
from dataclasses import asdict
from zipfile import BadZipFile

from .core import Report, compare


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
        "--json", action="store_true", help="print machine-readable JSON"
    )
    parser.add_argument(
        "--fail-on-review",
        action="store_true",
        help="return 1 if any change needs review",
    )
    args = parser.parse_args(argv)
    try:
        report = compare(args.before, args.after)
    except (OSError, ValueError, BadZipFile, RuntimeError, EOFError, zlib.error) as exc:
        print(f"wheelshift: {_safe(str(exc))}", file=sys.stderr)
        return 2
    print(json.dumps(asdict(report), indent=2) if args.json else render(report))
    return int(args.fail_on_review and report.needs_review)


if __name__ == "__main__":
    sys.exit(main())
