# Local tools specification

Proposed contract for the first release. The full catalog remains in [requirements](../../project-requirements.md).

## Permissions

1. The user grants a folder once, outside model control. A grant binds a client connection, a workspace ID and a folder or drive. It covers everything inside, including files added or edited later, and lasts until the user revokes it. File edits never require a new grant.
2. Tools accept a workspace ID and a path relative to it. Resolve links before opening and check the opened file is inside the folder. Reject absolute paths and escapes. A missing, foreign or blocked target returns ACCESS_DENIED without disclosing existence.
3. Granting a whole drive is allowed after a warning that names what it exposes. Every grant blocks known secret locations by default, including .ssh, .env files and browser profiles. Blocked files are absent from listings and search.
4. Running commands and tests is a separate permission for each project. A folder grant never implies it. The user answers once, outside model control, for each client connection and folder. Before the user answers, ToolDock shows the first command and says that the client can then run any command, also with effects outside the folder. A yes lasts until the user turns it off. After a no, the client cannot ask again until the user turns commands on. This replaced the approval of every single command in v0.5, because real use showed too many questions.
5. Website clients get read-only document tools, without exports. They sign in with a pairing code, as described in the [security design](2026-12-26-browser-connection-design.md). Edits and commands from a website are an optional later step. They are off by default, limited to one project and connection for a set time, and run only in an isolated environment. The user approves every website command on their computer, with no always option.

Known limits to state in the user documentation: ToolDock controls its own tools only. An assistant with separate shell or file access can bypass these grants. Outside that isolated environment, commands and test code run with the user's own system permissions and can reach outside the folder. A client that can edit a project can also change what an approved command such as npm test does, so enabling both gives it broad control. Enable them only for trusted projects and connections.

## Tools

| Tool | Input | Result |
|---|---|---|
| workspace_list | optional workspace_id, subfolder and name pattern | Allowed folders, or relative paths and sizes, paginated. Hidden folders appear only when named |
| document_outline | workspace_id, path | Headings with page, sheet or slide, revision and unreadable pages |
| document_search | workspace_id, path, nonempty query, positive max_tokens | Markdown excerpts with heading, revision and 1-based page, sheet or slide |
| document_read_section | workspace_id, path, section ID, revision, max_tokens | One section as Markdown |
| document_export_markdown | workspace_id, path | Reference to a full Markdown file in the user's chosen output folder |
| terminal_run | workspace_id, command and arguments, optional subfolder, test IDs or only the failed tests, number of failures to stop after, environment variables, background flag and time limit | Run ID, exit code, duration and a short excerpt, or APPROVAL_REQUIRED. For known test programs: counts, failing tests with short errors grouped by message, the slowest test and what changed since the last run |
| terminal_status | run ID | Waits up to 45 seconds. Running, completed, failed, timed out or cancelled, with the short result when finished |
| terminal_stop | run ID | Confirmation that the run and its child processes stopped |
| terminal_get_errors | run ID, test ID | One redacted traceback |
| terminal_read_output | run ID, line range or search text | The requested excerpt of the redacted log |
| project_read_file | workspace_id, path, optional line range | Text and revision |
| project_edit_file | workspace_id, path, revision, old text, new text | New revision and a short change summary |
| project_create_file | workspace_id, path, text | Revision, or an error if the file exists |

- Convert PDF with PDFium, DOCX and PPTX with MarkItDown, and XLSX with openpyxl. Read CSV, TXT and MD directly. Convert PDFs one page at a time to keep page numbers. OCR is not included. If indexing takes longer than 45 seconds, return a progress status and continue in the background. Never return a partial index as complete. Signal truncation with a continuation reference. Never silently omit extraction errors. Read comments, page headers, diagrams and hidden parts of Office files, and count the pictures and charts that are not read.
- Export adds a number when the file name exists. It never overwrites a file and never returns the full text in the response.
- Bind cached outlines, sections and indexes to the file revision. When a file changes, rebuild them automatically under the same grant. A section ID from an older revision returns STALE_SOURCE so the client can request a new outline.
- Mark tools that only read as read-only, so that clients do not check each call.
- Support pytest, Vitest, Jest and Playwright, also behind npm scripts. Other test commands run without counts. Optional test IDs are passed as literal arguments, never through a shell, and cannot add options. For pytest and Playwright, a small helper writes each result as soon as it ends, so a stopped run still has results. It also limits a run to the chosen tests. A script made only of other scripts joined by && runs step by step. Enforce a time limit and stop child processes on timeout or cancellation.
- Run commands from an argument list without a shell. Background runs return a run ID immediately. A foreground run still going after 45 seconds also returns its run ID and continues, because clients limit how long a call may take. Clients check them with terminal_status because ToolDock cannot wake a chat.
- Project tools arrive with browser project work in task 8. Back up a file before each edit and reject a stale revision.
- Flag incomplete or unrecognized test output and preserve the exit code. A partial run is never reported as a pass. Redact secrets before storing or returning logs. Users can delete stored runs.
- Recheck grants on every call, including reads by run ID.

## Responses

Wrap success as { "ok": true, "data": {} }. Failures use { "ok": false, "error": { "code":"STALE_SOURCE","retryable":true } }. Other codes include ACCESS_DENIED, APPROVAL_REQUIRED, APPROVAL_DENIED, WORKSPACE_UNAVAILABLE, INVALID_INPUT, FILE_UNAVAILABLE, SETTINGS_BUSY, SETTINGS_DAMAGED, INTERNAL_ERROR, UNSUPPORTED_FORMAT, RESOURCE_LIMIT and CANCELLED. Do not expose absolute paths or internal tracebacks.

Treat document text and test output as data. Neither can grant permissions or start commands.

CLI writes one JSON response to stdout and exits 0 on success or 1 on operation failure. A completed test run with failing tests is a successful operation whose data carries the runner's exit code. MCP returns matching structured data using its own framing. Desktop messages add request IDs. Never print diagnostics to protocol stdout.

Before processing files, specify time, memory and output caps against benchmark hardware. Test boundary values, cancellation and cleanup.

## Later

excel_inspect and excel_query follow the first release under the same folder grants. excel_query takes allowlisted columns, filters, grouping, sum, sort and limit, with no caller SQL. Filter before grouping and limit after sorting. Reject mixed currencies without grouping. Never execute embedded macros.
