# ToolDock

**Let your AI search a 500-page PDF without reading all of it.**

ToolDock runs on your computer and connects to AI apps such as Claude Code. You choose a folder. Your AI can then find answers in your documents and tell you which page they came from.

> **Early development.** Version 0.1 works on Windows and is still being tested. It is not on PyPI yet.

## What it does

- Reads PDF, Word, Excel, PowerPoint, CSV, TXT and Markdown files
- Gives the AI an outline, search results or one section, instead of the whole file
- Keeps page, slide and sheet numbers, so answers can be checked
- Says when a page is a scan it cannot read, or when an Excel result is missing
- Only opens folders you allow, never changes your documents and blocks common secret files
- Shows estimated token savings by day, month and year

Your files are converted on your computer. The parts your AI asks for are sent to that AI.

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

## Commands

| Command | What it does |
|---|---|
| `tooldock setup` | Connect AI apps and choose a folder |
| `tooldock allow FOLDER` / `revoke FOLDER` | Add or remove a folder |
| `tooldock connect APP` / `disconnect APP` | Add or remove one AI app |
| `tooldock status` | Show apps and folders |
| `tooldock stats` | Show usage. Add `--day`, `--month` or `--year` |
| `tooldock export-folder FOLDER` | Choose where Markdown exports are saved |
| `tooldock doctor` | Find problems and how to fix them |

## Good to know

- Scanned pages are reported, not read. There is no OCR yet.
- Excel and CSV tables are limited to the first 5,000 rows. ToolDock says so when that happens.
- Token savings are estimates compared with reading each document in full.
- ToolDock limits its own tools only. An AI app that can already open files or run commands can still do that without ToolDock.

## Develop

~~~powershell
uv sync --locked
uv run --locked pytest -q
uv run --locked ruff check .
~~~

The code is in `src/tooldock`, with folders named after what they do. The [plan](docs/superpowers/plans/2026-12-19-foundation.md) explains the structure, rules and next versions. See also the [tool details](docs/superpowers/specs/local-tools.md) and [requirements](docs/project-requirements.md).

The desktop app in `desktop` is an empty window for now. It needs Node 24, stable Rust and the [Tauri prerequisites](https://v2.tauri.app/start/prerequisites/). From that folder, run `npm ci` and then `npm run tauri dev`. The [desktop guide](docs/desktop-guide.html) explains how it will work.

## License

[Apache 2.0](LICENSE)
