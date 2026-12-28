"""Opt-in source inspection and concrete dependency checks."""

import ast
from collections.abc import Iterable
from zipfile import ZipFile

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from packaging.version import Version


def conflicts(dependencies: set[str], pins: Iterable[str]) -> list[str]:
    """Check direct requirements applicable to the current interpreter."""
    versions = {}
    for pin in pins:
        req = Requirement(pin)
        specs = list(req.specifier)
        if (
            req.marker
            or req.extras
            or req.url
            or len(specs) != 1
            or specs[0].operator != "=="
        ):
            raise ValueError(f"expected a single name==version pin: {pin}")
        name = canonicalize_name(req.name)
        version = Version(specs[0].version)
        if name in versions and versions[name] != version:
            raise ValueError(
                f"conflicting pins for {name}: {versions[name]} and {version}"
            )
        versions[name] = version
    if not versions:
        return []
    problems = []
    for line in sorted(dependencies):
        dep = Requirement(line)
        version = versions.get(canonicalize_name(dep.name))
        if version is None or (dep.marker and not dep.marker.evaluate({"extra": ""})):
            continue
        if dep.url:
            problems.append(f"{dep.name} uses a direct URL, cannot verify {version}")
        elif not dep.specifier.contains(version, prereleases=True):
            problems.append(f"{dep.name}=={version} does not satisfy {dep.specifier}")
    return problems


def _definitions(
    body: list[ast.stmt], prefix: str, result: dict[str, str], *, methods: bool = False
) -> None:
    for node in body:
        if not isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if node.name.startswith("_") and not (methods and node.name == "__init__"):
            continue
        key = prefix + node.name
        if isinstance(node, ast.ClassDef):
            result[key] = "class"
            if not methods:
                _definitions(node.body, key + ".", result, methods=True)
        else:
            kind = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
            result[key] = f"{kind}({ast.unparse(node.args)})"


def symbols(archive: ZipFile, path: str) -> dict[str, str]:
    """Parse a bounded Python module without importing it."""
    with archive.open(path) as source:
        data = source.read(2_097_153)
    if len(data) > 2_097_152:
        raise ValueError("source exceeds 2 MiB")
    tree = ast.parse(data, filename=path)
    result: dict[str, str] = {}
    _definitions(tree.body, path + ":", result)
    return result
