"""Command-line interface for Wheelshift."""

import argparse
import json
import sys
import zlib
from dataclasses import asdict
from http.client import HTTPException
from importlib.metadata import version
from pathlib import Path
from zipfile import BadZipFile

from .core import Report, compare
from .pypi import compare_pypi, history
from .report import html_report


def _safe(text: str) -> str:
    return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in text)


def _show_selection(before: str, after: str, tag: str | None = None) -> None:
    suffix = f" (tag: {tag})" if tag else ""
    print(_safe(f"wheelshift: {before} -> {after}{suffix}"), file=sys.stderr)


def render(report: Report) -> str:
    unit = "byte" if abs(report.size_delta) == 1 else "bytes"
    title = f"{report.project}  {report.before} -> {report.after}  ({report.size_delta:+,} {unit})"
    rows = [f"{c.severity.upper():6}  {c.kind:20}  {c.detail}" for c in report.changes]
    return "\n".join(map(_safe, [title, *(rows or ["No tracked changes."])]))


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    mode = argv.pop(0) if argv and argv[0] in ("compare", "history") else "local"
    parser = argparse.ArgumentParser(
        prog="wheelshift" + ("" if mode == "local" else " " + mode),
        description="Compare local wheels, or use 'wheelshift compare PACKAGE OLD [NEW]' or 'wheelshift history PACKAGE'.",
    )
    parser.add_argument(
        "--version", action="version", version="wheelshift " + version("wheelshift")
    )
    if mode != "local":
        parser.add_argument("project", help="public PyPI project")
    if mode == "history":
        parser.add_argument("--limit", type=int, default=10)
        parser.add_argument("--json", action="store_true")
        args = parser.parse_args(argv)
        try:
            rows = history(args.project, args.limit)
        except (OSError, ValueError, HTTPException, KeyError) as exc:
            parser.error(_safe(str(exc)))
        print(
            json.dumps(rows, indent=2)
            if args.json
            else "\n".join(
                _safe(f"{row['version']:16} {row['bytes']:12,} B  {row['filename']}")
                for row in rows
            )
        )
        return 0
    parser.add_argument(
        "before", help="version or latest" if mode == "compare" else "previous wheel"
    )
    if mode == "compare":
        parser.add_argument(
            "after",
            nargs="?",
            default="latest",
            help="version, latest (default), or local .whl",
        )
    else:
        parser.add_argument("after")
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="show wheel filenames and the selected PyPI tag on stderr",
    )
    parser.add_argument(
        "--advice", action="store_true", help="include migration checks in text output"
    )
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
        if mode == "compare":
            report = compare_pypi(
                args.project,
                args.before,
                args.after,
                api=args.api,
                pins=args.pin,
                on_selection=_show_selection if args.verbose else None,
            )
        else:
            if args.verbose:
                _show_selection(Path(args.before).name, Path(args.after).name)
            report = compare(args.before, args.after, api=args.api, pins=args.pin)
        if args.html:
            if args.html.exists() and any(
                args.html.samefile(path)
                for path in (args.before, args.after)
                if Path(path).exists()
            ):
                raise ValueError("report would overwrite an input wheel")
            args.html.write_text(html_report(report), encoding="utf-8")
    except (
        OSError,
        ValueError,
        BadZipFile,
        RuntimeError,
        EOFError,
        zlib.error,
        HTTPException,
        KeyError,
    ) as exc:
        print(f"wheelshift: {_safe(str(exc))}", file=sys.stderr)
        return 2
    print(json.dumps(asdict(report), indent=2) if args.json else render(report))
    if args.advice and not args.json:
        advice = {
            "api": "Run callers against both versions. Check renamed parameters, positional calls and removed methods.",
            "dependency": "Check deployed versions with --pin and regenerate your lock file in a clean environment.",
            "python": "Test the oldest Python version you support against the new Requires-Python range.",
            "file": "Check package-data rules and verify imports and resources in a clean installation.",
            "command": "Update scripts and CI jobs that invoke removed or retargeted commands.",
            "gui_command": "Update desktop launchers and shortcuts that invoke removed or retargeted GUI entry points.",
        }
        for group in sorted(
            {c.kind.split(".")[0] for c in report.changes if c.severity == "review"}
        ):
            print(f"  {group}: {advice[group]}")
    return int(args.fail_on_review and report.needs_review)


if __name__ == "__main__":
    sys.exit(main())
