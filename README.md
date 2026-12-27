# ToolDock

**Let your AI search a 500-page PDF or a 2,000-test run without reading all of it.**

ToolDock runs on your computer and connects to AI apps such as Claude Code. You choose a folder. Your AI can then find answers in your documents, with page numbers, and run commands and tests with short results.

> **Early development.** Version 0.8 is a beta and is tested mainly on Windows. When a release is out, you find it under [Releases](https://github.com/nafis0x/tooldock/releases). You can also build it from this repository. It is not on PyPI yet.

## What it does

- Reads PDF, Word, Excel, PowerPoint, CSV, TXT and Markdown files
- Gives the AI an outline, search results or one section, instead of the whole file
- Keeps page, slide and sheet numbers, so answers can be checked
- Reads comments, page headers and hidden parts of Office files, and shows Excel values like Excel does
- Says what it could not read, such as scanned pages, pictures or a missing Excel result
- Runs commands after you allow it once for a folder, and returns a short result, with the full log one request away
- Counts pytest, Vitest, Jest and Playwright results exactly, says what changed since the last run, and never calls an unfinished run passed
- Runs only the tests that failed, so your AI can check a fix in seconds, and shows failures with the same message once
- Only opens folders you allow, never changes your documents and blocks common secret files
- Shows about how many tokens and how much money it saved, and how long commands ran
- Has a desktop app for everything, so no terminal is needed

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
| Codex | Used on a real project with versions 0.4 and 0.5 |
| Claude Code | Accepts the connection. Real use is still being tested |
| Gemini CLI, VS Code chat, Claude Desktop | Settings are written and tested. Not tried in the real apps yet |
| Claude and ChatGPT in the browser | Sign-in follows their documentation. Not tried on the real websites yet |
| Gemini in the browser | Experimental. Google limits custom apps to some users |

## Desktop app

The app does everything below without a terminal. To build the Windows installer you need uv, Node 24 and stable Rust with the [Tauri prerequisites](https://v2.tauri.app/start/prerequisites/):

~~~powershell
uv sync --group desktop
cd desktop
npm ci
npm run installer
~~~

The installer appears in `desktop/src-tauri/target/release/bundle/nsis`. It includes everything, so the computer that installs it does not need Python, Node or Rust. It is not signed yet, so Windows shows a warning.

When there is a new version, ToolDock shows **Update now**. It asks GitHub once a day, and you can turn that off in Settings. Your open chats stay connected during an update. Commands that are running stop. A few updates need a restart of your AI apps, and ToolDock says so. In VS Code, press Ctrl+Shift+P and choose **Reload Window**.

Closing the window keeps ToolDock in the tray, so it can ask you when an AI app needs a yes. Right-click the tray icon to quit.

## Run commands and tests

The first time an AI app wants to run a command in a folder, ToolDock asks you. Click **Allow** in the desktop app, or run `tooldock approve` in a terminal. After that, this AI app can run commands in that folder without asking again.

**Allow this only for apps and folders you trust.** The AI can then run any command, and a command can also change or delete files outside the folder. You can turn it off at any time in **Folders**, or with `tooldock stop-commands FOLDER`. **Activity** shows every command, how long it took and how many tokens it saved.

## Use it from a website

Claude, ChatGPT or Gemini in the browser can read folders you choose while ToolDock is open. They can never run commands or change files.

In the desktop app, open **Websites** and follow the steps. The app gets the program it needs after you click a button:

| Choice | Good to know |
|---|---|
| **Try it now** | Uses [Cloudflare](https://github.com/cloudflare/cloudflared). Needs no account, but the address changes each time. Cloudflare could technically read what is sent |
| **Use it every day** | Uses [Tailscale](https://tailscale.com/download). Keeps the same address, and Tailscale cannot read your documents. Needs a free account |
| **My own web address** | Any https address that forwards to `http://127.0.0.1:47823` |

If you use Claude, the Claude Desktop app is easier, because it needs none of this.

In a terminal, install Tailscale or `cloudflared` yourself, then run:

~~~powershell
tooldock browser D:\Reports --tunnel tailscale
~~~

Add the address it shows as a custom connector on the website. The website then opens a ToolDock page, where you type the pairing code. Never give that code to anyone.

This part has not had an independent security review yet. The [security design](docs/superpowers/specs/2026-12-26-browser-connection-design.md) explains how it is protected.

## Commands

| Command | What it does |
|---|---|
| `tooldock setup` | Connect AI apps and choose a folder |
| `tooldock allow FOLDER` / `revoke FOLDER` | Add or remove a folder |
| `tooldock connect APP` / `disconnect APP` | Add or remove one AI app |
| `tooldock allow-commands FOLDER` / `stop-commands FOLDER` | Turn AI commands on or off in a folder |
| `tooldock approve` | Answer an AI app that wants to run commands. Add `--watch` to stay open |
| `tooldock runs` | Show recent commands. Add a run ID for its log, or `--clear` |
| `tooldock browser FOLDER` | Let a website read a folder while this runs |
| `tooldock status` | Show apps and folders |
| `tooldock stats` | Show usage. Add `--day`, `--month` or `--year` |
| `tooldock export-folder FOLDER` | Choose where Markdown exports are saved |
| `tooldock doctor` | Find problems and how to fix them |

## Good to know

- Scanned pages are reported, not read. There is no OCR yet.
- Excel and CSV tables are limited to the first 5,000 rows. ToolDock says so when that happens.
- Text inside pictures and charts is not read. ToolDock counts them and says so. Slides show the numbers of their charts.
- Tests may run for 60 minutes and other commands for 10. Your AI can ask for more.
- Commands run with your normal access to the computer. They are not in a sandbox.
- ToolDock hides common passwords and keys in logs, but cannot recognize every secret.
- Savings are estimates compared with reading each document or log in full. Money uses the public API price of the model you choose in Settings. An AI that uses quiet options may save much of this by itself.
- ToolDock limits its own tools only. An AI app that can already open files or run commands can still do that without ToolDock.

## Develop

~~~powershell
uv sync --locked
uv run --locked pytest -q
uv run --locked ruff check .
~~~

The code is in `src/tooldock`, with folders named after what they do. The [plan](docs/superpowers/plans/2026-12-19-foundation.md) explains the structure, rules and next versions. See also the [tool details](docs/superpowers/specs/local-tools.md) and [requirements](docs/project-requirements.md).

`desktop/connect` holds the small program that AI apps start. It keeps open chats connected while ToolDock is updated. Test it with `cargo test` there.

To work on the desktop app, run `npm ci` and then `npm run tauri dev` in `desktop`. It uses the Python in `.venv`. For the screens alone, `npm run dev` opens them in a browser with example data. The [desktop guide](docs/desktop-guide.html) explains how desktop apps work.

## Release a version

1. Change the version in `pyproject.toml`, `desktop/package.json`, `desktop/src-tauri/Cargo.toml` and `desktop/src-tauri/tauri.conf.json`.
2. Write what is new in `docs/release-notes.md`, and in a few lines in `docs/update-text.md`. The app shows the short one.
3. Push a tag with the same number, such as `v0.8.0`. GitHub builds everything and makes a draft release.
4. Check the draft on GitHub, then publish it. Do not mark it as a pre-release, or installed apps will not find it.

GitHub needs the secret `TAURI_SIGNING_PRIVATE_KEY` for this. Without that key, nobody can publish updates for installed apps, so keep a safe copy.

## License

[Apache 2.0](LICENSE)
