"""The last step of a release, with the same subfolders as on GitHub."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
FILES = {
    "nsis/ToolDock_1_x64-setup.exe": "windows-x86_64",
    "macos/ToolDock.app.tar.gz": "darwin-aarch64",
    "deb/ToolDock_1_amd64.deb": "linux-x86_64-deb",
}


def release(folder: Path, tag: str) -> subprocess.CompletedProcess:
    command = [sys.executable, "desktop/scripts/latest_json.py", str(folder), tag, "me/tooldock"]
    return subprocess.run(command, check=False, cwd=ROOT, capture_output=True, text=True)


def test_files_for_a_release(tmp_path):
    for name in [*FILES, "dmg/ToolDock_1_aarch64.dmg"]:
        (tmp_path / name).parent.mkdir()
        (tmp_path / name).write_text("app")
    settings = json.loads((ROOT / "desktop/src-tauri/tauri.conf.json").read_text("utf-8"))
    tag = f"v{settings['version']}"
    # Without its signature, an update would be refused by every installed app.
    unsigned = release(tmp_path, tag)
    assert unsigned.returncode == 1 and "Need one -setup.exe file" in unsigned.stderr
    for name in FILES:
        (tmp_path / f"{Path(name).name}.sig").write_text(f"seal of {name}")
    assert "app is version" in release(tmp_path, "v0.0.1").stderr
    done = release(tmp_path, tag)
    assert done.returncode == 0, done.stderr
    # The release takes everything in the folder, so there must be no folders left.
    assert all(file.is_file() for file in tmp_path.iterdir())
    latest = json.loads((tmp_path / "latest.json").read_text("utf-8"))
    for name, platform in FILES.items():
        assert latest["platforms"][platform] == {
            "url": f"https://github.com/me/tooldock/releases/download/{tag}/{Path(name).name}",
            "signature": f"seal of {name}",
        }
    assert latest["notes"].startswith("- ")
