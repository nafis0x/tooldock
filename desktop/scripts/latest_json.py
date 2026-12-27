"""Writes latest.json, which tells installed apps about a new version.

Usage: latest_json.py FOLDER TAG OWNER/REPOSITORY
"""

import json
import shutil
import sys
from pathlib import Path

ENDINGS = {
    "windows-x86_64": "-setup.exe",
    "darwin-aarch64": ".app.tar.gz",
    "linux-x86_64-deb": ".deb",
}


def bring_up(folder: Path) -> None:
    """Move all files out of the subfolders, such as nsis and dmg, that GitHub keeps."""
    for file in [file for file in folder.rglob("*") if file.is_file()]:
        file.replace(folder / file.name)
    for inner in folder.iterdir():
        if inner.is_dir():
            shutil.rmtree(inner)


def main(folder: Path, tag: str, repository: str) -> None:
    version = json.loads(Path("desktop/src-tauri/tauri.conf.json").read_text("utf-8"))["version"]
    if tag != f"v{version}":
        raise SystemExit(f"The tag is {tag}, but the app is version {version}.")
    notes = Path("docs/update-text.md").read_text("utf-8").strip()
    platforms = {}
    bring_up(folder)
    for platform, ending in ENDINGS.items():
        files = [file for file in folder.iterdir() if file.name.endswith(ending)]
        signature = [file.with_name(f"{file.name}.sig").exists() for file in files]
        if signature != [True]:
            names = ", ".join(sorted(file.name for file in folder.iterdir()))
            # GitHub shows this line on the public page of the run.
            raise SystemExit(f"::error::Need one {ending} file with its .sig. Found: {names}")
        file = files[0]
        platforms[platform] = {
            "url": f"https://github.com/{repository}/releases/download/{tag}/{file.name}",
            "signature": file.with_name(f"{file.name}.sig").read_text("utf-8"),
        }
    latest = {"version": version, "notes": notes, "platforms": platforms}
    (folder / "latest.json").write_text(json.dumps(latest, indent=2), "utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2], sys.argv[3])
