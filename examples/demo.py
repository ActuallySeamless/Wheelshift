"""Create two small example wheels with valid RECORD entries."""

import base64
import csv
import hashlib
import io
from pathlib import Path
from zipfile import ZipFile


def build(
    folder: Path,
    version: str,
    *,
    name: str = "orchard",
    python: str = ">=3.10",
    dependencies: tuple[str, ...] = (),
    commands: str = "",
    gui_commands: str = "",
    files: dict[str, str] | None = None,
) -> Path:
    stem = f"{name}-{version}"
    path = folder / f"{stem}-py3-none-any.whl"
    root = f"{stem}.dist-info"
    metadata = f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\nRequires-Python: {python}\n"
    metadata += "".join(f"Requires-Dist: {dep}\n" for dep in dependencies)
    members = {
        f"{root}/METADATA": metadata,
        f"{root}/WHEEL": "Wheel-Version: 1.0\nGenerator: demo\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
        **(files or {}),
    }
    sections = []
    if commands:
        sections.append("[console_scripts]\n" + commands)
    if gui_commands:
        sections.append("[gui_scripts]\n" + gui_commands)
    if sections:
        members[f"{root}/entry_points.txt"] = "\n\n".join(sections) + "\n"
    record = io.StringIO()
    writer = csv.writer(record)
    with ZipFile(path, "w") as wheel:
        for member, content in members.items():
            data = content.encode()
            wheel.writestr(member, data)
            digest = (
                base64.urlsafe_b64encode(hashlib.sha256(data).digest())
                .rstrip(b"=")
                .decode()
            )
            writer.writerow([member, "sha256=" + digest, len(data)])
        writer.writerow([f"{root}/RECORD", "", ""])
        wheel.writestr(f"{root}/RECORD", record.getvalue())
    return path


if __name__ == "__main__":
    folder = Path(__file__).resolve().parent
    build(
        folder,
        "1.0",
        commands="harvest = orchard:main",
        files={
            "orchard/__init__.py": "def main(): print('apple')\n",
            "orchard/py.typed": "",
        },
    )
    build(
        folder,
        "1.1",
        python=">=3.11",
        dependencies=("rich>=13",),
        files={"orchard/__init__.py": "def main(fruit): print(fruit)\n"},
    )
