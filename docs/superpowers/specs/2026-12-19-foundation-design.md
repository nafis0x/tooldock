# ToolDock foundation design

[Requirements](../../project-requirements.md) define the 56 capabilities and business rules. This design records the selected stack and supersedes the open language choice. The first release order is in section 7 of the requirements. Later release groups remain unassigned.

## Intent and boundary

Give assistants compact, verifiable answers while users retain control of files and commands. Set up one independent project at D:\ToolDock. The current deliverable comprises specs, plans, isolated dependencies, buildable starter projects and checks. File processing, remote access, command execution and public distribution require subsequent implementation. No production permissions, credentials, background services or public listeners in the starter.

## Approaches

The owner selected a Python engine shared by MCP and CLI plus a Tauri 2 shell with React and TypeScript. This preserves Python document tooling and an accessible web UI at the cost of packaging two runtimes. Python with Qt simplifies runtime management but changes the UI stack. All Rust simplifies bundling but increases document integration work.

## Proposed implementation choices

- One root pyproject and uv lock. Python 3.12, Pydantic contracts, official MCP SDK, openpyxl for Excel, MarkItDown for Word and PowerPoint, pypdfium2 for PDF and standard SQLite. Add DuckDB and FastAPI only when a feature needs them. pytest and Ruff for development.
- src/tooldock uses folders named after their purpose, listed in the [plan](../plans/2026-12-19-foundation.md#folder-structure). The CLI and MCP server call shared tools, which check permissions before calling documents or terminal code. Feature code never imports UI or transport code. Mirror folders in tests. benchmarks keeps synthetic inputs and measurement scripts separate.
- desktop holds npm, Vite and TypeScript. desktop/src-tauri holds Cargo, Rust and desktop configuration. Build a minimal offline shell with no plugins or filesystem grants. Test on Windows first. Install only missing toolchains and build prerequisites. No feature code in setup.
- During development use Vite locally. The eventual packaged app starts one bundled Python worker, exchanges request IDs and JSON over pipes and stops it on Quit. Keep logs on stderr. A separately launched local MCP server uses stdio and the same Python services. Scope each session to a client and workspace. Never infer client identity from model arguments.
- The browser connector is opt-in and outbound from the desktop. Require paired, expiring grants. Defer relay hosting and identity provider selection. No hosted parsing.

## Contracts and sequence

Start with a local connection and read-only documents. The user grants a folder or drive once, outside model control, and the grant lasts until revoked. Tools take a workspace ID and a relative path. document_search(workspace_id, path, query, max_tokens) returns cited excerpts. Running approved commands and tests needs a separate permission per project. See the [contracts](local-tools.md). Return stable typed errors for denied, stale, unsupported and oversized requests. Keep absolute paths and secrets out of responses. No writes on failure. Recheck grants and revision before result reuse. A changed file invalidates cached results, not the grant. Never run macros on open.

The order is foundation, folder grants, local MCP and CLI connection, Markdown converter, command and test runner, desktop app, then website connection. Project work from the browser is an optional later step. Excel follows the first release. Later modules depend on the same contracts. Define per-engine limits and fixtures before implementation. Builder chooses internal filenames, UI styling and compatible patch versions. Separate plans cover implementation. No release dates implied.

## Acceptance

Verify a locked Python sync, imports, tests and lint. Type-check and bundle the React UI, compile the Rust host and check the desktop build where prerequisites permit. Record any blocked checks. Preserve existing docs. Track all feature IDs with dependencies and acceptance checks. Do not claim client compatibility or token savings until measured.