// Builds the Python engine and the helper into src-tauri/engine, where the installer picks them up.
import { spawnSync } from "node:child_process";
import { copyFileSync, existsSync, rmSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const desktop = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const root = path.resolve(desktop, "..");
const python = path.join(root, ".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
if (!existsSync(python)) {
  console.error("Python is not set up. In the project folder, run: uv sync --group desktop");
  process.exit(1);
}
for (const old of ["src-tauri/engine", "src-tauri/target/release/engine"]) {
  rmSync(path.join(desktop, old), { recursive: true, force: true });
}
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
if (build.status !== 0) process.exit(build.status ?? 1);

const licenses = [path.join(desktop, "scripts/licenses.py"), path.join(desktop, "src-tauri/engine/licenses.txt")];
if (spawnSync(python, licenses, { stdio: "inherit" }).status !== 0) process.exit(1);

const connect = path.join(desktop, "connect");
const helper = spawnSync("cargo", ["build", "--release", "--locked"], { stdio: "inherit", cwd: connect });
if (helper.status !== 0) process.exit(helper.status ?? 1);
const name = process.platform === "win32" ? "tooldock-connect.exe" : "tooldock-connect";
copyFileSync(path.join(connect, "target/release", name), path.join(desktop, "src-tauri/engine", name));
