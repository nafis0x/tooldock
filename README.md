# ToolDock

**Let your AI search a 500-page PDF or a 2,000-test run without reading all of it.**

ToolDock runs on your computer and connects to AI apps such as Claude Code. You choose a folder. Your AI can then find answers in your documents, with page numbers, and run the commands you approve.

> **Early development.** Version 0.3 is tested mainly on Windows. The core tests also pass on Mac and Linux. There is no download yet, so build it from this repository. It is not on PyPI yet.

## What it does

- Reads PDF, Word, Excel, PowerPoint, CSV, TXT and Markdown files
- Gives the AI an outline, search results or one section, instead of the whole file
- Keeps page, slide and sheet numbers, so answers can be checked
- Says when a page is a scan it cannot read, or when an Excel result is missing
- Runs commands you approve and returns a short result, with the full log one request away
- Counts pytest, Vitest and Jest results exactly, and never calls an unfinished run passed
- Only opens folders you allow, never changes your documents and blocks common secret files
- Shows estimated token savings by day, month and year
- Has a desktop app for setup, approvals, activity and savings, so no terminal is needed

Your files are converted on your computer. The parts and results your AI asks for are sent to that AI.

## Get started

You need [uv](https://docs.astral.sh/uv/getting-started/installation/). From a copy of this repository:

~~~powershell
uv tool install --python 3.12 .
tooldock setup
~~~

Setup finds your AI apps, connects them and asks for a folder. Then restart your AI app and ask:

> What documents can you see in ToolDock?

| AI app | Status |
|---|---|
| Claude Code | Accepts the connection. Real use is still being tested |
| Gemini CLI, VS Code, Codex, Claude Desktop | Settings are written and tested. Not tried in the real apps yet |
| Claude, ChatGPT and Gemini in the browser | Planned |

## Desktop app

The app does everything below without a terminal. To build the Windows installer you need uv, Node 24 and stable Rust with the [Tauri prerequisites](https://v2.tauri.app/start/prerequisites/):

~~~powershell
uv sync --group desktop
cd desktop
npm ci
npm run installer
~~~

The installer appears in `desktop/src-tauri/target/release/bundle/nsis`. It includes everything, so the computer that installs it does not need Python, Node or Rust. It is not signed yet, so Windows shows a warning.

Closing the window keeps ToolDock in the tray, so it can ask you about new commands. Right-click the tray icon to quit.

## Run commands and tests

Commands are off until you turn them on for a folder:

~~~powershell
tooldock allow-commands D:\Projects\shop
tooldock approve --watch
~~~

Keep the second command open while you work. It shows each new command and lets you allow it once, always or never. Long commands continue in the background.

## Commands

| Command | What it does |
|---|---|
| `tooldock setup` | Connect AI apps and choose a folder |
| `tooldock allow FOLDER` / `revoke FOLDER` | Add or remove a folder |
| `tooldock connect APP` / `disconnect APP` | Add or remove one AI app |
| `tooldock allow-commands FOLDER` / `stop-commands FOLDER` | Turn AI commands on or off in a folder |
| `tooldock approve` | Answer waiting requests. Add `--watch` to stay open |
| `tooldock runs` | Show recent commands. Add a run ID for its log, or `--clear` |
| `tooldock status` | Show apps and folders |
| `tooldock stats` | Show usage. Add `--day`, `--month` or `--year` |
| `tooldock export-folder FOLDER` | Choose where Markdown exports are saved |
| `tooldock doctor` | Find problems and how to fix them |

## Good to know

- Scanned pages are reported, not read. There is no OCR yet.
- Excel and CSV tables are limited to the first 5,000 rows. ToolDock says so when that happens.
- Approved commands run with your normal access to the computer. They are not in a sandbox.
- ToolDock hides common passwords and keys in logs, but cannot recognize every secret.
- Token savings are estimates compared with reading each document or log in full. An AI that uses quiet options may save much of this by itself.
- ToolDock limits its own tools only. An AI app that can already open files or run commands can still do that without ToolDock.

## Develop

~~~powershell
uv sync --locked
uv run --locked pytest -q
uv run --locked ruff check .
~~~

The code is in `src/tooldock`, with folders named after what they do. The [plan](docs/superpowers/plans/2026-12-19-foundation.md) explains the structure, rules and next versions. See also the [tool details](docs/superpowers/specs/local-tools.md) and [requirements](docs/project-requirements.md).

To work on the desktop app, run `npm ci` and then `npm run tauri dev` in `desktop`. It uses the Python in `.venv`. For the screens alone, `npm run dev` opens them in a browser with example data. The [desktop guide](docs/desktop-guide.html) explains how desktop apps work.

## License

[Apache 2.0](LICENSE)
