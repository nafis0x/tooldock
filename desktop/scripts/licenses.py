"""Writes one text file with the licenses of everything that is packed into the desktop app.

Usage: python licenses.py OUTPUT_FILE, with the Python that packs the engine.
"""

import importlib.metadata
import json
import re
import subprocess
import sys
from pathlib import Path

DESKTOP = Path(__file__).resolve().parents[1]
LICENSE_FILE = re.compile(r"(licen[sc]e|copying|copyright|notice|authors)", re.IGNORECASE)
# These have no license file of their own. The files in desktop/licenses come from their projects.
SAME_TEXT = {
    "alloc-stdlib": "alloc-no-stdlib",
    "tauri-plugin": "tauri",
    "webview2-com-macros": "webview2-com",
    "webview2-com-sys": "webview2-com",
}
# name -> (version, license, address of the source code, license texts)
Packages = dict[str, tuple[str, str, str, list[str]]]


def python_packages() -> Packages:
    """Everything that ToolDock needs, and what those packages need."""
    found: Packages = {}
    waiting = ["tooldock"]
    while waiting:
        try:
            package = importlib.metadata.distribution(waiting.pop())
        except importlib.metadata.PackageNotFoundError:
            continue  # Only needed on another system.
        facts = package.metadata
        name = facts["Name"]
        if name in found:
            continue
        files = [
            file
            for file in package.files or []
            if "/licenses/" in file.as_posix()
            or (LICENSE_FILE.search(file.name) and file.suffix in ("", ".txt", ".md", ".rst"))
        ]
        kinds = [
            line.rsplit(" :: ", 1)[-1]
            for line in facts.get_all("Classifier") or []
            if line.startswith("License ::")
        ]
        links = dict(line.split(", ", 1) for line in facts.get_all("Project-URL") or [])
        address = next(
            (
                links[key]
                for key in ("Source", "Source Code", "Repository", "Homepage")
                if key in links
            ),
            facts.get("Home-page") or "",
        )
        license_name = facts.get("License-Expression") or " ".join(kinds) or facts.get("License")
        texts = [read(Path(str(package.locate_file(file)))) for file in files]
        found[name] = (package.version, (license_name or "").split("\n")[0], address, texts)
        waiting += [
            re.match(r"[\w.-]+", need)[0]
            for need in package.requires or []
            if "extra ==" not in need or name == "markitdown"
        ]
    folder = Path(sys.base_prefix)
    texts = [
        read(file)
        for file in (
            folder / "LICENSE.txt",
            folder / f"lib/python3.{sys.version_info.minor}/LICENSE.txt",
        )
        if file.exists()
    ]
    version = sys.version.split()[0]
    found["Python"] = (version, "PSF-2.0", "https://github.com/python/cpython", texts)
    return found


def rust_packages(folder: Path) -> Packages:
    host = subprocess.run(["rustc", "-vV"], capture_output=True, text=True, check=True).stdout
    system = re.search(r"host: (\S+)", host)[1]
    command = ["cargo", "metadata", "--locked", "--format-version=1", "--filter-platform", system]
    answer = subprocess.run(command, cwd=folder, capture_output=True, check=True).stdout
    return {
        package["name"]: (
            package["version"],
            package["license"] or "",
            package["repository"] or "",
            license_texts(Path(package["manifest_path"]).parent),
        )
        for package in json.loads(answer)["packages"]
        if package["source"]  # Without one, it is ToolDock itself.
    }


def window_packages() -> Packages:
    lock = json.loads((DESKTOP / "package-lock.json").read_text(encoding="utf-8"))
    found: Packages = {}
    for place, facts in lock["packages"].items():
        if place and not facts.get("dev"):
            name = place.split("node_modules/")[-1]
            texts = license_texts(DESKTOP / place)
            found[name] = (
                facts["version"], facts.get("license", ""), f"https://www.npmjs.com/package/{name}", texts
            )  # fmt: skip
    return found


def license_texts(folder: Path) -> list[str]:
    files = sorted(file for file in folder.iterdir() if LICENSE_FILE.search(file.name))
    return [read(file) for file in files if file.is_file() and file.suffix not in (".py", ".rs")]


def read(file: Path) -> str:
    return file.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").strip()


def main(output: Path) -> None:
    packages = python_packages()
    for folder in (DESKTOP / "src-tauri", DESKTOP / "connect"):
        packages |= rust_packages(folder)
    packages |= window_packages()
    packages.pop("tooldock")
    lines = [
        "ToolDock is open source, under the Apache License 2.0. Its text is the first one below.",
        "It includes the packages in this list. Their license texts follow after the list.",
        "",
    ]
    users: dict[str, list[str]] = {read(DESKTOP.parent / "LICENSE"): ["ToolDock"]}
    for name, (version, license_name, address, texts) in sorted(
        packages.items(), key=lambda item: item[0].lower()
    ):
        lines.append(f"{name} {version} - {license_name or 'see its text'} - {address}")
        if not any(texts):
            same = SAME_TEXT.get(name, name)
            own = DESKTOP / "licenses" / f"{same}.txt"
            texts = [read(own)] if own.exists() else packages[same][3]
        for text in filter(None, texts):
            users.setdefault(text, []).append(name)
        if not any(texts):
            lines.append("    This package names its license, but its project has no license text.")
    for text, names in users.items():
        lines += ["", "=" * 80, f"License text of: {', '.join(dict.fromkeys(names))}", "", text]
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote the licenses of {len(packages)} packages ({output.stat().st_size // 1000} KB).")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
