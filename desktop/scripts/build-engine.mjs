// Builds the Python engine into src-tauri/engine, where the installer picks it up.
import { spawnSync } from "node:child_process";
import { existsSync, rmSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const desktop = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const root = path.resolve(desktop, "..");
const python = path.join(root, ".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
if (!existsSync(python)) {
  console.error("Python is not set up. In the project folder, run: uv sync --group desktop");
  process.exit(1);
}
rmSync(path.join(desktop, "src-tauri/engine"), { recursive: true, force: true });
const options = [
  "--noconfirm",
  "--log-level=WARN",
  `--distpath=${path.join(desktop, "src-tauri")}`,
  `--workpath=${path.join(desktop, "src-tauri/target/engine")}`,
];
const build = spawnSync(python, ["-m", "PyInstaller", ...options, "engine.spec"], {
  stdio: "inherit",
  cwd: path.join(desktop, "engine"),
});
process.exit(build.status ?? 1);
