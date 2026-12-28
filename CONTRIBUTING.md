# Help with ToolDock

Thank you! Good reports help as much as code.

## Without code

- **Tell us about a problem or a wrong answer** with the [form](https://github.com/nafis0x/tooldock/issues/new/choose).
- **Try it on a Mac or on Linux.** Nobody has tested the app there by hand yet.
- **Try an AI app** that the [README](README.md#ai-apps) calls untested, and tell us what happens.

For a bigger change, please open an issue first, so you do not work for nothing.

## Set up the code

You need [uv](https://docs.astral.sh/uv/getting-started/installation/).

~~~powershell
uv sync --locked
uv run --locked pytest -q
uv run --locked ruff check .
uv run --locked ruff format --check .
~~~

GitHub runs the same checks on Windows and Linux for every pull request. After merging, it also uses a Mac. The app itself is built and opened only for a release.

| Folder | What is in it |
|---|---|
| `src/tooldock` | The engine in Python. Folders are named after what they do, such as `documents` and `terminal` |
| `desktop/src` | The window in React. One file for each screen |
| `desktop/src-tauri` | The app around it in Rust: tray icon, notifications, updates and installer |
| `desktop/connect` | The small program that AI apps start. It keeps chats connected during an update |
| `tests` | The tests, in the same folders as the engine |
| `benchmarks` | The [test behind our numbers](benchmarks/README.md) |
| `docs/project` | [Plans, decisions and known issues](docs/project/README.md) |

## The desktop app

You also need Node 24 and stable Rust with the [Tauri prerequisites](https://v2.tauri.app/start/prerequisites/).

~~~powershell
uv sync --group desktop
cd desktop
npm ci
npm run tauri dev
~~~

- `npm run dev` opens only the screens in a browser, with example data. Add `?pictures` to the address for the data in the README pictures.
- `npm run installer` builds the installer for your system in `desktop/src-tauri/target/release/bundle`.
- `cargo test` in `desktop/connect` tests the small program.

## Rules

- **Simple words** in the app, the docs and the messages. A new user should always know what a button does.
- **Never hide a problem from the AI.** If something could not be read or did not finish, say so.
- **Add a test** for every fix.
- **Keep answers short.** ToolDock exists to save tokens. A test checks the size of the tool list.
- Use only made-up or public files in tests.
