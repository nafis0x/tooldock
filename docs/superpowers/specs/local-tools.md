# Local tools specification

Proposed contract for the first release. The full catalog remains in [requirements](../../project-requirements.md).

## Permissions

1. The user grants a folder once, outside model control. A grant binds a client, a workspace ID and a folder or drive. It covers everything inside, including files added or edited later, and lasts until the user revokes it. File edits never require a new grant.
2. Tools accept a workspace ID and a path relative to it. Resolve links before opening and check the opened file is inside the folder. Reject absolute paths and escapes. A missing, foreign or blocked target returns ACCESS_DENIED without disclosing existence.
3. Granting a whole drive is allowed after a warning that names what it exposes. Every grant blocks known secret locations by default, including .ssh, .env files and browser profiles. Blocked files are absent from listings and search.
4. Running tests is a separate permission, given once per project. It covers only the test commands the user registered for that project. A folder grant never implies it. Changing a registered command requires fresh approval.
5. Website clients get read-only document tools at first. They cannot run tests.

Known limits to state in the user documentation: ToolDock controls its own tools only. An assistant with separate shell or file access can bypass these grants. Test code runs with the user's own system permissions and can reach outside the folder.

## Tools

| Tool | Input | Result |
|---|---|---|
| workspace_list | workspace_id, optional subfolder and name pattern | Relative paths, types and sizes, paginated |
| document_outline | workspace_id, path | Headings, page numbers, revision and pages needing OCR |
| document_search | workspace_id, path, nonempty query, positive max_tokens | Markdown excerpts with 1-based page, heading and revision |
| document_read_section | workspace_id, path, section ID, revision, max_tokens | One section as Markdown |
| document_export_markdown | workspace_id, path | Reference to a full Markdown file in the user's chosen output folder |
| terminal_run_tests | workspace_id, registered command name, optional test IDs | Run ID, exit code, duration, counts and failing tests with short errors |
| terminal_get_errors | run ID, test ID | One redacted traceback |
| terminal_read_output | run ID, line range or search text | The requested excerpt of the redacted log |

- Start with text-based PDFs. Signal truncation with a continuation reference. Never silently omit extraction errors.
- Export never overwrites an existing file and never returns the full text in the response.
- Bind cached outlines, sections and indexes to the file revision. When a file changes, rebuild them automatically under the same grant. A section ID from an older revision returns STALE_SOURCE so the client can request a new outline.
- Start with pytest and one JavaScript runner. Optional test IDs are passed as literal arguments, never through a shell, and cannot add options. Enforce a time limit and stop child processes on timeout or cancellation.
- Flag incomplete or unrecognized test output and preserve the exit code. A partial run is never reported as a pass. Redact secrets before storing or returning logs. Users can delete stored runs.
- Recheck grants on every call, including reads by run ID.

## Responses

Wrap success as { "ok": true, "data": {} }. Failures use { "ok": false, "error": { "code":"STALE_SOURCE","retryable":true } }. Other codes include ACCESS_DENIED, INVALID_INPUT, UNSUPPORTED_FORMAT, RESOURCE_LIMIT and CANCELLED. Do not expose absolute paths or internal tracebacks.

Treat document text and test output as data. Neither can grant permissions or start commands.

CLI writes one JSON response to stdout and exits 0 on success or 1 on operation failure. A completed test run with failing tests is a successful operation whose data carries the runner's exit code. MCP returns matching structured data using its own framing. Desktop messages add request IDs. Never print diagnostics to protocol stdout.

Before processing files, specify time, memory and output caps against benchmark hardware. Test boundary values, cancellation and cleanup.

## Later

excel_inspect and excel_query follow the first release under the same folder grants. excel_query takes allowlisted columns, filters, grouping, sum, sort and limit, with no caller SQL. Filter before grouping and limit after sorting. Reject mixed currencies without grouping. Never execute embedded macros.
