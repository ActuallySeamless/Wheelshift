"""Read distribution metadata and compare the installed payload."""

from __future__ import annotations

import configparser
import re
from collections.abc import Iterable
from dataclasses import dataclass
from email.parser import BytesHeaderParser
from pathlib import Path
from zipfile import ZipFile

from packaging.requirements import InvalidRequirement, Requirement

from .analysis import conflicts, module_api


@dataclass(frozen=True)
class Change:
    severity: str
    kind: str
    detail: str


@dataclass(frozen=True)
class Report:
    project: str
    before: str
    after: str
    size_delta: int
    changes: tuple[Change, ...]

    @property
    def needs_review(self) -> bool:
        return any(change.severity == "review" for change in self.changes)


@dataclass
class _Wheel:
    name: str
    version: str
    python: str
    dependencies: set[str]
    commands: dict[str, str]
    gui_commands: dict[str, str]
    files: dict[str, tuple[int, int]]
    api: dict[str, str]
    exports: dict[str, set[str]]
    skipped: set[str]

    @property
    def size(self) -> int:
        return sum(size for size, _ in self.files.values())


def _metadata(archive: ZipFile, path: str) -> bytes:
    with archive.open(path) as stream:
        data = stream.read(4_194_305)
    if len(data) > 4_194_304:
        raise ValueError(f"{path} exceeds the 4 MiB metadata limit")
    return data


def _commands(data: bytes) -> tuple[dict[str, str], dict[str, str]]:
    parser = configparser.ConfigParser(interpolation=None, delimiters=("=",))
    parser.optionxform = str  # type: ignore[method-assign]
    try:
        parser.read_string(data.decode("utf-8"))
    except configparser.Error as exc:
        raise ValueError("invalid entry_points.txt") from exc
    console = (
        dict(parser.items("console_scripts"))
        if parser.has_section("console_scripts")
        else {}
    )
    gui = dict(parser.items("gui_scripts")) if parser.has_section("gui_scripts") else {}
    return console, gui


def _read(path: str | Path, inspect_api: bool) -> _Wheel:
    with ZipFile(path) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)):
            raise ValueError("duplicate archive member")
        roots = [
            n.split("/")[0]
            for n in names
            if re.fullmatch(r"[^/]+\.dist-info/METADATA", n)
        ]
        if len(roots) != 1:
            raise ValueError("expected one top-level .dist-info/METADATA")
        root = roots[0]
        headers = BytesHeaderParser().parsebytes(_metadata(archive, root + "/METADATA"))
        if headers.defects or any(
            len(headers.get_all(key, [])) != 1 for key in ("Name", "Version")
        ):
            raise ValueError("invalid or missing Name/Version metadata")
        name = re.sub(r"[-_.]+", "-", str(headers["Name"]).strip()).lower()
        version = str(headers["Version"]).strip()
        if not name or not version:
            raise ValueError("empty Name or Version")
        entry = root + "/entry_points.txt"
        commands, gui_commands = (
            _commands(_metadata(archive, entry)) if entry in names else ({}, {})
        )
        data_prefix = root.removesuffix(".dist-info") + ".data/"
        files = {}
        api = {}
        exports: dict[str, set[str]] = {}
        skipped = set()
        remaining = 32 * 1024 * 1024
        for info in archive.infolist():
            member = info.filename
            if info.is_dir() or member.startswith(root + "/"):
                continue
            if member.startswith(data_prefix):
                member = ".data/" + member.removeprefix(data_prefix)
            if member in files:
                raise ValueError(f"ambiguous member: {member}")
            files[member] = (info.file_size, info.CRC)
            if inspect_api and member.endswith(".py"):
                if info.file_size > remaining:
                    skipped.add(member)
                    continue
                remaining -= info.file_size
                try:
                    module_symbols, module_exports = module_api(archive, info.filename)
                except (SyntaxError, ValueError, RecursionError):
                    skipped.add(member)
                else:
                    api[member] = module_symbols
                    if module_exports is not None:
                        exports[member] = module_exports
        return _Wheel(
            name,
            version,
            str(headers.get("Requires-Python", "")).strip(),
            {str(d).strip() for d in headers.get_all("Requires-Dist", [])},
            commands,
            gui_commands,
            files,
            {key: value for module in api.values() for key, value in module.items()},
            exports,
            skipped,
        )


def _requirements(lines: set[str]) -> dict[Requirement | str, str]:
    """Match equivalent requirement spellings while retaining original text."""
    result: dict[Requirement | str, str] = {}
    for line in sorted(lines):
        try:
            result[Requirement(line)] = line
        except InvalidRequirement:
            result[line] = line
    return result


def compare(
    before: str | Path,
    after: str | Path,
    *,
    api: bool = False,
    pins: Iterable[str] = (),
) -> Report:
    """Compare two wheel paths in release order, without installing either."""
    old, new = _read(before, api), _read(after, api)
    if old.name != new.name:
        raise ValueError(f"different projects: {old.name} and {new.name}")
    changes = []
    for problem in conflicts(new.dependencies, pins):
        changes.append(Change("review", "dependency.conflict", problem))
    skipped = old.skipped | new.skipped
    for module in sorted(skipped):
        changes.append(Change("review", "api.skipped", module))
    removed_exports: set[str] = set()
    for module, names in old.exports.items():
        if module in skipped:
            continue
        new_names = new.exports.get(module)
        for name in names:
            key = f"{module}:{name}"
            if (new_names is not None and name not in new_names) or (
                new_names is None and key not in new.api
            ):
                removed_exports.add(key)
    for key in sorted(old.api.keys() | removed_exports):
        if key.rsplit(":", 1)[0] in skipped:
            continue
        if key in removed_exports or key not in new.api:
            changes.append(Change("review", "api.removed", key))
        elif old.api[key] != new.api[key]:
            changes.append(
                Change(
                    "review", "api.changed", f"{key} {old.api[key]} -> {new.api[key]}"
                )
            )
    if old.python != new.python:
        changes.append(
            Change(
                "review",
                "python.changed",
                f"{old.python or 'unspecified'} -> {new.python or 'unspecified'}",
            )
        )
    previous, candidate = (
        _requirements(old.dependencies),
        _requirements(new.dependencies),
    )
    for dep in sorted(previous[key] for key in previous.keys() - candidate.keys()):
        changes.append(Change("review", "dependency.removed", dep))
    for dep in sorted(candidate[key] for key in candidate.keys() - previous.keys()):
        changes.append(Change("review", "dependency.added", dep))
    for prefix, before_cmds, after_cmds in (
        ("command", old.commands, new.commands),
        ("gui_command", old.gui_commands, new.gui_commands),
    ):
        for cmd in sorted(before_cmds.keys() | after_cmds.keys()):
            if cmd not in after_cmds:
                changes.append(Change("review", f"{prefix}.removed", cmd))
            elif cmd not in before_cmds:
                changes.append(Change("info", f"{prefix}.added", cmd))
            elif before_cmds[cmd] != after_cmds[cmd]:
                changes.append(
                    Change(
                        "review",
                        f"{prefix}.changed",
                        f"{cmd}: {before_cmds[cmd]} -> {after_cmds[cmd]}",
                    )
                )
    for path in sorted(old.files.keys() | new.files.keys()):
        if path not in new.files:
            changes.append(Change("review", "file.removed", path))
        elif path not in old.files:
            changes.append(Change("info", "file.added", path))
        elif old.files[path] != new.files[path]:
            changes.append(Change("info", "file.changed", path))
    return Report(
        old.name, old.version, new.version, new.size - old.size, tuple(changes)
    )
