# ToolDock in a terminal

You can do almost everything without the window. [Install ToolDock from the source code](install.md#from-the-source-code) first.

| Command | What it does |
|---|---|
| `tooldock setup` | Connect AI apps and choose a folder |
| `tooldock allow FOLDER` / `revoke FOLDER` | Add or remove a folder |
| `tooldock connect APP` / `disconnect APP` | Add or remove one AI app |
| `tooldock allow-commands FOLDER` / `stop-commands FOLDER` | Turn AI commands on or off in a folder |
| `tooldock approve` | Answer an AI app that wants to run commands. Add `--watch` to stay open |
| `tooldock runs` | Show recent commands. Add a run ID for its log, or `--clear` |
| `tooldock browser FOLDER` | Let a [website](websites.md) read a folder while this runs |
| `tooldock status` | Show apps and folders |
| `tooldock stats` | Show usage. Add `--day`, `--month` or `--year` |
| `tooldock export-folder FOLDER` | Choose where Markdown exports are saved |
| `tooldock doctor` | Find problems and how to fix them |
