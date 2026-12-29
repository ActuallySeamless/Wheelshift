"""Read public PyPI wheels without installing or extracting them."""

from __future__ import annotations

import hashlib
import json
import warnings
from collections.abc import Callable, Iterable
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

from packaging.tags import Tag, sys_tags
from packaging.utils import canonicalize_name, parse_wheel_filename
from packaging.version import InvalidVersion, Version

from .core import Report, compare

MAX_BYTES = 100 * 1024 * 1024


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _fetch(url: str, limit: int) -> bytes:
    try:
        with build_opener(_NoRedirect).open(url, timeout=30) as response:
            data = response.read(limit + 1)
    except HTTPError as exc:
        raise ValueError(f"PyPI HTTP {exc.code} for {url}") from exc
    if len(data) > limit:
        raise ValueError(f"download exceeds {limit} bytes")
    return data


def _invalid_response(detail: str) -> ValueError:
    return ValueError(f"invalid PyPI response: {detail}")


def _release_files(files: object, field: str) -> list[dict]:
    if not isinstance(files, list):
        raise _invalid_response(f"{field} must be an array")
    for position, item in enumerate(files):
        path = f"{field}[{position}]"
        if not isinstance(item, dict):
            raise _invalid_response(f"{path} must be an object")
        for key in ("filename", "packagetype"):
            if not isinstance(item.get(key), str) or not item[key]:
                raise _invalid_response(f"{path}.{key} must be text")
        if item["packagetype"] != "bdist_wheel":
            continue
        if not isinstance(item.get("url"), str) or not item["url"]:
            raise _invalid_response(f"{path}.url must be text")
        if type(item.get("size")) is not int:
            raise _invalid_response(f"{path}.size must be an integer")
        digests = item.get("digests")
        if (
            not isinstance(digests, dict)
            or not isinstance(digests.get("sha256"), str)
            or not digests["sha256"]
        ):
            raise _invalid_response(f"{path}.digests.sha256 is required")
    return files


def _index(project: str, version: str = "latest") -> dict:
    name = canonicalize_name(project, validate=True)
    suffix = "" if version == "latest" else "/" + quote(str(Version(version)), safe="")
    data = json.loads(
        _fetch(f"https://pypi.org/pypi/{name}{suffix}/json", 32 * 1024 * 1024)
    )
    if not isinstance(data, dict):
        raise _invalid_response("expected an object")
    info = data.get("info")
    if not isinstance(info, dict):
        raise _invalid_response("info must be an object")
    for key in ("name", "version"):
        if not isinstance(info.get(key), str) or not info[key]:
            raise _invalid_response(f"info.{key} must be text")
    if canonicalize_name(info["name"]) != name:
        raise ValueError("unexpected PyPI project")
    if version != "latest" and Version(info["version"]) != Version(version):
        raise ValueError("unexpected PyPI release")
    _release_files(data.get("urls"), "urls")
    data["explicit_version"] = version != "latest"
    return data


def _candidates(index: dict) -> dict:
    info = index["info"]
    candidates = {}
    for item in sorted(index["urls"], key=lambda f: f["filename"]):
        if item["packagetype"] != "bdist_wheel" or (
            item.get("yanked") and not index.get("explicit_version")
        ):
            continue
        name, version, build, tags = parse_wheel_filename(item["filename"])
        if name != canonicalize_name(info["name"]) or version != Version(
            info["version"]
        ):
            continue
        for tag in tags:
            if tag not in candidates or candidates[tag][0] < build:
                candidates[tag] = (build, item)
    return {tag: value[1] for tag, value in candidates.items()}


def _select(*indexes: dict) -> tuple[Tag, list[dict]]:
    groups = [_candidates(index) for index in indexes]
    for tag in sys_tags():
        if all(tag in group for group in groups):
            return tag, [group[tag] for group in groups]
    raise ValueError("no common wheel tag for this interpreter. Try two local wheels")


def _download(item: dict, destination: Path) -> Path:
    if item.get("yanked"):
        warnings.warn(
            f"PyPI has withdrawn {item['filename']!a}. Inspect only.", stacklevel=2
        )
    url = urlsplit(item["url"])
    if url.scheme != "https" or url.netloc != "files.pythonhosted.org":
        raise ValueError("unexpected PyPI file host")
    size = item["size"]
    if not 0 < size <= MAX_BYTES:
        raise ValueError("wheel exceeds 100 MiB or is empty")
    data = _fetch(item["url"], size)
    if (
        len(data) != size
        or hashlib.sha256(data).hexdigest() != item["digests"]["sha256"]
    ):
        raise ValueError("wheel size or SHA-256 mismatch")
    destination.write_bytes(data)
    return destination


def compare_pypi(
    project: str,
    before: str,
    after: str = "latest",
    *,
    api: bool = False,
    pins: Iterable[str] = (),
    on_selection: Callable[[str, str, str], None] | None = None,
) -> Report:
    """Compare two PyPI versions, optionally using a local candidate .whl path."""
    baseline = _index(project, before)
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        if after.lower().endswith(".whl"):
            candidate = Path(after)
            if not candidate.is_file():
                raise ValueError(f"missing candidate: {candidate}")
            name, _, _, tags = parse_wheel_filename(candidate.name)
            if name != canonicalize_name(project):
                raise ValueError("candidate filename is for a different project")
            available = _candidates(baseline)
            matched = next(
                (tag for tag in sys_tags() if tag in tags and tag in available), None
            )
            if matched is None:
                raise ValueError(
                    "local candidate has no common supported wheel tag with baseline"
                )
            first = available[matched]
            filename = candidate.name
        else:
            target = _index(project, after)
            matched, (first, second) = _select(baseline, target)
            filename = second["filename"]
            candidate = _download(second, folder / "after.whl")
        if on_selection is not None:
            on_selection(first["filename"], filename, str(matched))
        previous = _download(first, folder / "before.whl")
        report = compare(previous, candidate, api=api, pins=pins)
        if report.project != canonicalize_name(project) or Version(
            report.before
        ) != Version(baseline["info"]["version"]):
            raise ValueError(
                "wheel metadata does not match the requested project or baseline"
            )
        if not after.lower().endswith(".whl") and Version(report.after) != Version(
            target["info"]["version"]
        ):
            raise ValueError("wheel metadata does not match the requested candidate")
        return report


def history(project: str, limit: int = 10) -> list[dict]:
    """Latest stable releases with compressed sizes for one shared supported tag."""
    if not 1 <= limit <= 50:
        raise ValueError("limit must be between 1 and 50")
    index = _index(project)
    by_version = index.get("releases")
    if not isinstance(by_version, dict):
        raise _invalid_response("releases must be an object")
    releases = []
    for label, files in by_version.items():
        try:
            version = Version(label)
        except InvalidVersion:
            continue
        if not version.is_prerelease:
            records = _release_files(files, f"releases[{label!r}]")
            if records:
                releases.append((version, label, records))
    supported = list(sys_tags())
    chosen = None
    rows = []
    for _, label, files in sorted(releases, reverse=True):
        options = _candidates(
            {"info": {"name": project, "version": label}, "urls": files}
        )
        if chosen is None:
            chosen = next((t for t in supported if t in options), None)
        if chosen in options:
            item = options[chosen]
            rows.append(
                {
                    "version": label,
                    "bytes": item["size"],
                    "filename": item["filename"],
                    "tag": str(chosen),
                }
            )
        if len(rows) == limit:
            break
    if not rows:
        raise ValueError("no supported stable wheels found")
    return rows[::-1]
