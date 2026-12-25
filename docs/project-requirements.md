# ToolDock — Product requirements

Draft 0.6 · 25 December 2026 · Independent open-source project

ToolDock gives AI assistants tools to find evidence in documents, analyze spreadsheets, produce verified Office files and run developer commands. Users stay in their preferred AI application. The assistant interprets the request and chooses operations. ToolDock performs the work and returns only the information needed for the next decision.

The name ToolDock reflects a single place where AI assistants can connect to tools for spreadsheets, documents and presentations. This is a working name pending public name and package availability checks.

## 1. Who benefits and why

- Office professionals need accurate answers from large reports and usable spreadsheets they can open and check.
- Analysts and finance teams need repeatable calculations with traceable sources and intact workbooks.
- Developers and agencies need one set of operations they can integrate across assistants and measure against existing workflows.

The project's goal is to build a reputation and attract client work. Start with developers who can supply representative documents and test suites and check results. The central hypothesis is that selective retrieval and local computation reduce total model context while maintaining accuracy. Users may also benefit from shorter waits, fewer retries and direct control over which data leaves their machine. Each benefit needs measurement.

## 2. What success looks like

### Find a number in a long report

A user asks how operating expenses changed between 2024 and 2025 in a 500-page annual report. The assistant requests an outline, searches for operating expenses and reads the relevant table and footnotes. ToolDock returns Markdown with column headings, years, units, section names and PDF page numbers. The assistant explains the change and cites the evidence. If the table is unreadable or figures conflict, surface the uncertainty.

### Analyze a workbook and deliver a report

A user asks for the ten most profitable products, monthly revenue and loss-making products across 150,000 sales records. The assistant inspects sheet names, column types and available tables. It selects the sales data and requests grouped sums. ToolDock computes locally and returns ranked totals, rows included, exclusions and source ranges. The assistant can ask for more detail without retrieving every row.

ToolDock can export a new summary workbook or add a dashboard sheet, charts and conditional formatting to a copy of the existing workbook after preview and validation.

### Reconcile invoices and prepare a presentation

This workflow extracts invoice identifiers and amounts from PDFs, compares them with an Excel purchase register and flags unmatched or duplicate records for review. The assistant writes a narrative using the verified totals. ToolDock fills a Word template and inserts the same charts into a PowerPoint deck. Each output links back to the underlying evidence.

## 3. Product feature catalog

This catalog records the full proposed scope. IDs are stable references. Their order carries no priority or release commitment. See section 7 for release planning. The local engine requires no proprietary model, training or separate model subscription.

### Workspace and file safety

| ID | Capability | How to verify |
|---|---|---|
| F01 | Allow users to grant access once to a local folder or drive, and to choose an output location. The grant covers files added or edited later and lasts until revoked. | A request outside the grant is denied, including via a link. New and edited files work without another grant. Granting a drive shows a warning. Known secret locations such as .ssh, .env files and browser profiles are blocked by default. Revocation prevents further reads. |
| F09 | Find, organize, copy, move and rename authorized files. | Preview destinations and report conflicts without overwriting files. |
| F10 | Preview edits, back up originals and restore versions. | Reject stale previews and demonstrate restoration after a failed edit. |
| F11 | Record operation history and access decisions. | Show the action, time, outcome and affected file identifier without recording sensitive contents. |

### Spreadsheets and analysis

| ID | Capability | How to verify |
|---|---|---|
| F02 | Inspect XLSX and CSV before reading data. | Return sheet or table names, detected headers, types and dimensions where known. Flag ambiguous headers and avoid dumping rows. |
| F03 | Read bounded ranges and run filters, grouping, totals, counts, sorting and top-N queries locally. | The sales example matches independently calculated totals. The response identifies ranges, included and excluded rows, and any truncation. |
| F04 | Distinguish formulas, cached values and literal values. | Missing formula results are reported. Cached values are labeled as potentially stale. Never silently count missing values as zero. |
| F07 | Create a new XLSX summary from computed results. | Reopen the output and check expected sheets, headers and totals before reporting success. The original remains byte-for-byte identical. |
| F12 | Create sheets, edit cells and ranges, write tables and apply formatting. | Reopen a copy and verify changed ranges and untouched sheets. |
| F13 | Write formulas and recalculate where supported. | Compare results with known answers and report unsupported functions or stale caches. |
| F14 | Build charts, pivot tables, dashboards and conditional formatting. | Verify source ranges, totals and highlights against the sales example. |
| F15 | Reconcile records across files and sheets. | Report matches, missing records and duplicates with source references. |
| F16 | Work with Google Sheets and OpenDocument spreadsheets. | Check supported reads and writes per format and respect cloud permissions. |

### PDF, Markdown and retrieval

| ID | Capability | How to verify |
|---|---|---|
| F05 | Convert text-based PDFs to structured Markdown and index sections locally. | Preserve page references and extractable headings, lists and tables. Report pages requiring OCR or uncertain extraction. |
| F06 | Provide outline, search, targeted section and table retrieval, plus explicit full Markdown export. | Return bounded excerpts with page references. A repeated query reuses the index. A changed source invalidates it. Full export returns a file reference by default. |
| F17 | Extract text from scans using OCR. | Identify scanned pages and flag unreadable or uncertain values for review. |
| F18 | Export selected Office content to Markdown. | Preserve available headings, tables and source locations such as slide or sheet names. |
| F19 | Index folders and search across documents by keyword or meaning. | Find relevant excerpts across files and exclude deleted or revoked sources. |
| F20 | Compare document versions. | Link additions, removals and changed figures to both versions where applicable. |
| F21 | Limit context, estimate tokens and reuse intermediate results. | Respect response budgets, signal truncation and invalidate stale results. |

### Word and presentations

| ID | Capability | How to verify |
|---|---|---|
| F22 | Inspect, create and edit Word and ODT documents using sections, tables and templates. | Replace a report section while preserving unrelated styles, headers and footers. |
| F23 | Inspect, create and edit PowerPoint, ODP and Google Slides presentations. | Populate a template with text, shapes, tables and charts using verified source data. |
| F24 | Check slide layout and export reports or presentations to PDF. | Flag known overlaps and overflow and verify page count and content after export. |

### AI clients and developer tools

| ID | Capability | How to verify |
|---|---|---|
| F08 | Expose the same operations through local MCP and a CLI. | Two compatible AI clients and the CLI complete the reference workflows with equivalent results. Record tested client versions. |
| F25 | Discover relevant tools through a registry and support third-party modules. | Load a sample module, expose its schema on demand and enforce the same permissions. Deny undeclared file and network access. Refuse untrusted modules when isolation is unavailable. |
| F26 | Provide an SDK and HTTP API for custom agents. | Run equivalent requests across adapters and compare results and errors. |
| F27 | Connect browser AI chats to ToolDock Desktop through an authenticated remote MCP connector paired with the local app. | From browser chat, search an authorized local PDF and receive cited excerpts. Disconnect the desktop app and verify that further local calls fail clearly. Reject reused pairing codes and expired or revoked sessions. |
| F42 | Connect desktop AI apps to ToolDock Desktop through local MCP or a supported authenticated connector. | From a desktop chat, inspect an authorized workbook and retrieve a summary without manually uploading it. |
| F43 | Connect AI extensions inside VS Code to ToolDock Desktop. | From extension chat, run an approved test in the selected project and retrieve one failure by run ID. Verify that a different workspace remains inaccessible. |
| F44 | Manage multiple AI connections in ToolDock Desktop. | Show client identity, status, workspace and allowed operations. Revoke one connection and verify the others retain their own grants. |

### Desktop, automation and business integrations

| ID | Capability | How to verify |
|---|---|---|
| F28 | Manage workspaces, drag-and-drop files, client setup and background indexing in a desktop app. | Connect a client, select a folder and stop indexing from the app. |
| F29 | Display usage, performance and token analytics. | Distinguish measured usage from estimates and show the comparison baseline. |
| F30 | Configure batch jobs, visual workflows and schedules. | Run a scheduled batch and retry failed items without duplicating successful outputs. |
| F31 | Connect Google Drive and Microsoft 365 storage. | Detect revisions before synchronization and respect revoked access. |
| F32 | Integrate CRM and automation services. Candidates include HubSpot, Salesforce, Zoho, GoHighLevel, n8n and WordPress. | Preview field mappings and verify an authorized update without duplicate records on retry. |
| F33 | Manage team permissions, shared indexes, audit history and private deployments. | Verify that users with different roles see only permitted files and actions. |

### Terminal Engine

An assistant requests a test run through MCP. ToolDock Desktop runs it locally and shows the developer the full redacted log. If three of 2,000 tests fail, the assistant receives counts, failure locations, short errors and a run ID. It can fetch one traceback, fix the issue and compare the next run. Local parsers handle this without a second model.

| ID | Capability | How to verify |
|---|---|---|
| F34 | Run authorized commands in a selected workspace. | Enforce execution permissions separately from file access. Show the command, arguments and working directory for approval when required. Denied commands never start. Enforce workspace, network, runtime and memory limits on child processes too. Refuse execution if required isolation is unavailable. |
| F35 | Run tests and summarize failures. | Return run ID, exit code, duration, outcome counts and failing test IDs with locations when available. Flag incomplete or unrecognized output and preserve the exit status. |
| F36 | Build projects and extract diagnostics. | A failed build returns the relevant errors and available source locations even when warnings dominate the log. |
| F37 | Run linters and group findings by rule and file. | Preserve counts and locations when grouping repeated warnings. Mark truncated lists. |
| F38 | Store local run history and display logs in the desktop app. | Capture standard output and error, redact secrets before storage and sharing, and disclose capture limits. Users can delete stored runs. |
| F39 | Search logs, retrieve line ranges and inspect errors or tracebacks by run ID. | Return only the requested excerpt within the response limit. Recheck workspace permissions on each read and deny revoked access. |
| F40 | Start background jobs, check status and stop managed processes. | Return a run ID immediately. Distinguish running, completed, failed, timed out and cancelled jobs. Cancellation leaves unrelated processes running. |
| F41 | Compare runs. | Identify new, persistent and resolved failures by stable identifiers. Flag skipped or unexecuted tests so they cannot count as fixes. |

Proposed tools include `terminal.execute`, `terminal.run_tests`, `terminal.build`, `terminal.lint`, `terminal.search_logs`, `terminal.read_output`, `terminal.get_errors`, `terminal.run_background`, `terminal.status`, `terminal.stop` and `terminal.compare_runs`.

Treat terminal output as untrusted data. Log text cannot authorize additional commands. A working directory alone does not restrict process access. Document the permissions and isolation available on each platform.

### Excel macros

| ID | Capability | How to verify |
|---|---|---|
| F45 | Read macro-enabled workbooks, detect macros and inspect accessible VBA source without running it. | Open a test workbook with an automatic startup macro. Confirm it never runs. Report protected or inaccessible source explicitly. |
| F46 | Preserve embedded macros when editing supported workbooks. | Verify the saved copy retains the original VBA project. If preservation cannot be verified, decline the edit and leave the source intact. |
| F47 | Run an existing macro only with explicit user permission through a compatible Office environment. Execution is disabled by default. | Opening a file or granting ordinary edit access never authorizes execution. Show the workbook and macro name before approval. Bind approval to that macro and file revision. A changed file requires fresh approval. Denial or an unavailable runtime leaves the macro unexecuted. |

Spreadsheet calculations, charts and report exports must also work independently of VBA.

### Database queries

| ID | Capability | How to verify |
|---|---|---|
| F48 | Query authorized databases with read-only access by default and return compact results. | Verify the default connection rejects writes, compare grouped totals with known answers, enforce access limits and indicate when returned rows are truncated. |

### Shared capabilities across engines

| ID | Capability | How to verify |
|---|---|---|
| F49 | Resume a saved workspace across conversations. | Reopen an authorized result after restarting ToolDock without reprocessing unchanged files. Recheck permissions and revisions before reuse. |
| F50 | Update indexes incrementally where the format permits. | After editing one section, compare search results with a fresh index. Reuse unaffected sections when safe and rebuild when changes cannot be isolated. |
| F51 | Pass intermediate results between tools by result ID. | Export extracted invoice rows to Excel using only the ID. Return counts, exceptions and output references to the assistant. Reject expired, stale or unauthorized IDs. |
| F52 | Preview supported changes without applying them. | Show affected resources and conflicts for a batch rename. Verify no files or external records changed. If simulation is unavailable, report that without executing the action. |
| F53 | Prevent duplicate changes when clients retry. | Retry an export after a lost response with the same operation ID and receive the original outcome. Reject changed arguments under that ID. If completion is unknown, report it before retrying. |
| F54 | Let callers set a response budget across engines, extending F21. | Request a 500-token search response. Include metadata in the estimate, label truncation and provide a continuation reference. If even metadata cannot fit, return a budget error. Never calculate totals on a truncated sample. |
| F55 | Support offline use with local assistants and the CLI. | With networking disabled, inspect a local workbook, query it and search an indexed PDF. Identify features requiring a connection. |
| F56 | Combine records from different formats into one table. | Map invoices from PDF, CSV and XLSX into common columns. Preserve source locations, flag missing fields and incompatible units, and report failed inputs. |

### Scope and open decisions

ToolDock includes formula recalculation (F13), OCR (F17), plugins (F25), the browser bridge (F27) and desktop management (F28, F44). The bridge routes requests to the local engine. Hosted processing and a dedicated billing system are outside the current scope.

Technical choices still open include the implementation language and stack, formula engine and compatibility coverage, database adapters and browser bridge architecture. Distribution decisions still open include macOS pricing and contribution platforms.

## 4. How integrations work

1. The user configures a supported client and grants a folder once. Running commands and tests needs a separate permission for each project.
2. The client discovers a small set of tools through Model Context Protocol (MCP).
3. The assistant requests an operation using a workspace ID, a path relative to the granted folder and structured arguments.
4. The engine checks permissions, input limits and file revision, then dispatches the operation to the appropriate format handler.
5. The engine returns compact data, evidence, warnings and an optional output reference. The assistant explains the result or requests another operation.

Proposed interfaces include `excel_inspect`, `excel_read_range`, `excel_query`, `excel_export_summary`, `document_outline`, `document_search`, `document_read_section`, `document_extract_table` and `document_export_markdown`. Names and schemas are provisional.

Example request after inspecting a workbook with one sales table and a single currency

```json
{
  "tool": "excel_query",
  "arguments": {
    "workspace_id": "finance",
    "path": "sales-2025.xlsx",
    "table": "Sales",
    "group_by": ["Product"],
    "sum": "Profit",
    "order_by": "sum_profit_desc",
    "limit": 10
  }
}
```

Apply the limit after aggregation. For a follow-up export, reuse the computed result by reference and reject it if the source revision changed.

### Browser, desktop and VS Code connections

Users configure ToolDock Desktop once and connect each assistant they choose. The assistant can request spreadsheet, document and terminal operations from the same local engine within its own grants. Users can allow PDF search from a browser while granting test execution only to a VS Code assistant. Website connections start with read-only document tools. Edits and commands from a website are an optional later step that requires isolation and approval of every command.

| Surface | Candidates to evaluate | Proposed connection |
|---|---|---|
| Browser chat | ChatGPT, Claude web, Gemini Apps | Pair an authenticated remote connector with ToolDock Desktop through an outbound connection initiated by the desktop app. |
| Desktop AI app | Claude Desktop, ChatGPT desktop, Codex desktop | Use local MCP where available. Test the paired connector separately for cloud-backed tools. |
| VS Code extension chat | GitHub Copilot Chat, Codex, Claude Code, Gemini Code Assist | Configure a supported tool interface inside the extension. Check where the extension runs for remote development. |

These are integration targets. Verify each client independently, including version, plan, region, administrator settings, supported actions and setup steps. A CLI running in the integrated terminal does not demonstrate extension chat support. Track Claude Code, Codex and Gemini CLI command-line integrations separately.

ToolDock Desktop checks each request against the paired client, workspace and operation. Keep execution and full logs on the device. Show which excerpts or outputs will reach the external assistant. Deny unpaired or revoked requests, and report offline status without queuing commands for automatic replay.

For cross-client validation, connect one client from each surface to the same test workspace. Run the same spreadsheet query from all three, compare results and verify the local history identifies each caller. Revoke browser access and confirm desktop and VS Code access still work. Publish results by client and surface.

- Keep the core independent of providers and transport so SDK, HTTP API and other tool-calling adapters can reuse it. Publish a compatibility matrix based on actual tests.

## 5. Reliability, privacy and efficiency

- Process locally by default. Explain that tool results supplied to a cloud assistant may leave the device. Keep indexes local, removable and subject to current permissions.
- Treat file contents as data. Embedded instructions cannot grant permissions or trigger actions. Avoid logging document contents and credentials.
- Bound file expansion, memory, execution time and response size. Clean temporary files after success, failure or cancellation. Return actionable errors for encrypted, corrupt or unsupported input.
- Keep tool definitions short. Paginate large results and distinguish a partial preview from a complete calculation. Never silently calculate on a sample.
- For edits, show the affected ranges and a change preview. Check for concurrent changes, save a separate copy, validate untouched formulas, formatting and supported objects, and provide recovery before allowing replacement. Decline edits when preservation cannot be verified.

### Acceptance checks across engines

- Scope stored results to the authorized workspace and caller. Recheck grants on every read, including reuse by another tool. Enforce storage and retention limits, remove expired data and let users clear it manually.
- When two assistants edit the same revision, check the revision again at commit. The second conflicting write must fail without overwriting the first.
- Support cancellation for long operations. Clean up temporary data and report any changes already committed. Return a stable error code, affected resource and retry guidance for failures.
- Test tool discovery with a large catalog. Measure schema tokens and load only relevant definitions where the client supports it. Include discovery, pagination and follow-up reads in total usage.
- For each large-file benchmark, record hardware, input size, elapsed time and peak memory. Set limits per supported workload before implementation and verify that exceeding them produces a clear error without a partial output presented as complete.
- Publish tested capabilities and limitations for Windows, macOS and Linux by client and engine. Mark untested combinations explicitly.

## 6. How to prove value

Use synthetic or authorized fixtures with known answers. Run identical prompts on the same model and client with native tools enabled, then with ToolDock. Include agent-written scripts and full Markdown extraction as separate baselines. Repeat cold and warm runs.

| Fixture | Check |
|---|---|
| Long annual report with similar tables | Correct years, units, figures, footnotes and page citations |
| 150,000 sales rows across sheets | Exact grouped totals, ranking and valid exported workbook |
| Repeated questions followed by a source edit | Index reuse and correct invalidation |
| Missing formula cache, scanned PDF and denied path | Report missing values, verify OCR or flag unreadable pages, and deny unauthorized access |

Compare the same test, build and lint tasks using the agent’s native terminal settings, quiet flags or `tail`, and ToolDock. Include a passing suite, a 2,000-test suite with three known failures and an interrupted run. Check diagnosis accuracy and count follow-up log reads through resolution. Local execution alone does not establish token savings.

Measure total input and output tokens including tool definitions, calls, results and retries, task success, elapsed time, peak memory and file integrity. Label estimates separately when usage is unavailable. Report failed tasks alongside successes.

Proposed quality checks include correct expected results on supported fixtures, zero unintended source modifications and repeatable completion in two clients. Investigate the earlier 70–90% token reduction ambition on targeted retrieval tasks. Publish measured results per task. If native tools perform equally well, revisit the workflow before expanding.

## 7. Release planning during implementation

The first release follows this order. The [foundation plan](superpowers/plans/2026-12-19-foundation.md) has the tasks.

| Step | Deliverable | Feature IDs |
|---|---|---|
| 1 | Folder grants and a local MCP and CLI connection | F01, F08 |
| 2 | Markdown converter with outline, search, section reading and export for text-based PDF, Word, Excel, PowerPoint, CSV and TXT files | F05, F06, F18, parts of F29 and F54 |
| 3 | Approved terminal commands, background runs, and test results for pytest and one JavaScript runner | F35, F40, parts of F34, F38 and F39 |
| 4 | Desktop app for folders, connections, logs and usage charts | F29, parts of F28, F42, F43 and F44 |
| 5 | Website connection, read-only at first | F27 |
| 6 | Optional: project edits and approved commands from the browser, with isolation | F27, parts of F10 and F34 |

Step 3 runs only commands the user has approved. The isolation requirements in F34 apply from step 6. Until then, tell users that commands run with their own system permissions. Benchmark steps 2 and 3 before expanding them. Excel and all other features remain unassigned.

Keep the catalog as the source of product scope. Plan later releases by grouping feature IDs by user workflow, dependencies, risk and benchmark evidence. Record supported formats, clients, limitations and tests for each selected feature. Split broad capabilities into smaller tasks as needed. Keep unassigned features in the catalog.

Before implementing each capability, write a capability specification and its error cases. Turn those cases into automated tests after the version is built and before it is released. Keep format handling separate from client adapters. Evaluate libraries against representative files and redistribution terms before choosing them.

## 8. Distribution and business model

Reputation and client work come first. Sponsorships and donations are enough revenue at this stage.

The macOS desktop app is the only paid offering. Its price and payment terms are undecided. Desktop apps for Windows, Linux and any other supported platforms are free.

The open-source engine, CLI and MCP server are free on every platform, including macOS. All other ToolDock features and integrations are free. The code is licensed under Apache 2.0.

Welcome community contributions through code, documentation, tests, bug reports and feature suggestions. Accept voluntary donations and sponsorships. Contributions are optional and never unlock exclusive features.

Track successful tasks, repeat usage, time saved and community participation.
