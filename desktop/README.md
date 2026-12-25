# ToolDock desktop

| Folder | What it does |
|---|---|
| `src` | The window, with one file for each screen. `engine.ts` lists everything it can ask for |
| `src-tauri` | The app shell in Rust: runs the engine, tray icon, notifications and installer |
| `engine` | Packs Python and ToolDock into one folder for people without Python |

All real work happens in Python, in `src/tooldock/desktop.py`. See the [main README](../README.md) for setup and building.
