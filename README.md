# ToolDock

> **Early development.** The features described in the docs are planned and do not work yet.

Local tools for AI assistants. This foundation contains a Python package and a standalone desktop shell. The shell has no connection to files, command execution or the Python package yet.

## Start here

- [Requirements](docs/project-requirements.md) and [capability map](docs/superpowers/specs/capability-map.md)
- [Architecture](docs/superpowers/specs/2026-12-19-foundation-design.md) and [tool contracts](docs/superpowers/specs/local-tools.md)
- [Implementation plan](docs/superpowers/plans/2026-12-19-foundation.md)
- [Desktop guide](docs/desktop-guide.html) and [benchmark protocol](benchmarks/README.md)

## Python environment

From the root with Python 3.12 and uv installed (python -m pip install --user uv on Windows):

~~~powershell
python -m uv sync --locked
python -m uv run --locked pytest -q
python -m uv run --locked ruff check .
~~~

Use src/tooldock/core for permissions and results, engines for format-specific logic and adapters for external protocols. Mirror those paths under tests. The current smoke suite checks imports only.

## Desktop development

Use Node 24, stable Rust, and the [Tauri prerequisites](https://v2.tauri.app/start/prerequisites/). Windows needs MSVC build tools, a Windows SDK and WebView2. Restart the terminal after toolchain installation.

~~~powershell
Set-Location desktop
npm.cmd ci
npm.cmd run build
cargo check --locked --manifest-path src-tauri/Cargo.toml
npm.cmd run tauri dev
~~~

The last command opens the app. To compile a native development binary without launching the window or producing an installer, run npm.cmd run tauri build -- --debug --no-bundle from desktop. On macOS and Linux use npm instead of npm.cmd.

Keep uv.lock, desktop/package-lock.json and desktop/src-tauri/Cargo.lock in source control. Keep local data and build output outside it. The app identifier is provisional.

## License

[Apache 2.0](LICENSE)
