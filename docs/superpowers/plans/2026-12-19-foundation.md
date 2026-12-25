# ToolDock foundation implementation plan

Revised 25 December 2026. Workbook inspection moved out of the first release.

> **For agentic workers:** Use superpowers:executing-plans or superpowers:subagent-driven-development task by task.

**Goal:** Connect local AI clients to ToolDock, then deliver the Markdown converter and test runner through that connection.

**Architecture:** A Python package owns permissions, documents and test runs. MCP and CLI adapters call the same services. The desktop app and website connection come after both features work locally.

**Tech Stack:** Python 3.12, uv, pytest, MCP, pdfplumber, SQLite. Later Rust, Tauri 2, TypeScript, React, Vite.

**Spec:** [Design](../specs/2026-12-19-foundation-design.md) and [contracts](../specs/local-tools.md)

## Global constraints
No public listeners before task 7. Keep absolute paths and secrets out of responses. Never modify source files.

## Review focus
- Foreign workspace IDs must reveal no file details.
- Links escaping the granted folder must fail.
- New and edited files must work under the existing grant.
- A changed document must invalidate cached results, never the grant.
- A folder grant must not allow test runs.
- An interrupted test run must not look like a pass.

## 1. Environment
- [x] Resolve pyproject.toml with uv sync. Check uv run pytest and uv run ruff check .
- [x] Install desktop packages. Run npm run build and npm run tauri build -- --debug --no-bundle from desktop. Verified on Windows with Rust 1.100.1.
- [x] Verify all three lockfiles exist and exclude local caches and binaries.
- [ ] Put the project under version control.

## 2. Folder grants
- [ ] In tests/core/test_grants.py cover foreign IDs, escaping links, absolute paths, blocked secrets, revocation, files added or edited after the grant, and grants that survive a restart.
- [ ] Run uv run pytest tests/core and confirm missing implementation.
- [ ] Implement core/grants.py under src/tooldock with resolve_read(client, workspace_id, relative_path). Return a validated open handle and revision.
- [ ] Add CLI commands for the user to grant, list and revoke folders. Warn before granting a whole drive.
- [ ] Rerun tests, review and commit.

## 3. Local connection
- [ ] In tests/adapters test adapters/cli.py and adapters/mcp.py against identical grants. Expect equal data and denial codes.
- [ ] Implement workspace_list through one shared service, served over MCP stdio and the CLI.
- [ ] Connect two named clients, for example Claude Code and Claude Desktop. Record versions, setup steps and failures.

## 4. Markdown converter
- [ ] In tests/engines/test_documents.py cover page numbers, repeated headings, tables, scanned pages, encrypted and corrupt files, truncation and unchanged original bytes.
- [ ] Confirm failure, then implement engines/documents.py for text-based PDFs with a cached outline and index.
- [ ] Add document_outline, document_search, document_read_section and document_export_markdown to both adapters.
- [ ] Edit a source file and verify the index rebuilds without a new grant.
- [ ] Run the document trials in the [validation plan](2026-12-19-validation.md) before continuing.

## 5. Test runner
- [ ] In tests/engines/test_runner.py cover passing, failing and interrupted runs, timeouts, child process cleanup, secret redaction, option injection through test IDs and denial without the run permission.
- [ ] Confirm failure, then implement engines/runner.py for pytest using registered commands only.
- [ ] Add terminal_run_tests, terminal_get_errors and terminal_read_output to both adapters.
- [ ] Add one JavaScript runner.
- [ ] Run the test runner trials in the validation plan.

## 6. Desktop app
- [ ] In desktop/src-tauri/src/lib.rs test worker exit mid-request before implementing dispatch. A crash must end the pending request.
- [ ] Implement request correlation and cleanup.
- [ ] Build screens to choose folders, approve test commands, view and revoke connections, and read full logs.

## 7. Website connection
- [ ] Write a separate design first. Websites cannot reach a local program directly, so this needs a public HTTPS relay or tunnel. Cover hosting cost, login, pairing, expiry and what the relay can see.
- [ ] Expose read-only document tools only. Verify that test runs are denied, revoked sessions fail and an offline desktop reports clearly.
