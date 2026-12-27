# ToolDock foundation implementation plan

Revised 25 December 2026. Workbook inspection moved out of the first release.

> **For agentic workers:** Use superpowers:executing-plans or superpowers:subagent-driven-development task by task.

**Goal:** Connect local AI clients to ToolDock, then deliver the Markdown converter and test runner through that connection.

**Architecture:** A Python package owns permissions, documents and test runs. MCP and CLI adapters call the same services. The desktop app and website connection come after both features work locally.

**Tech Stack:** Python 3.12, uv, pytest, MCP, pypdfium2, MarkItDown, openpyxl, SQLite. Later Rust, Tauri 2, TypeScript, React, Vite.

**Spec:** [Design](../specs/2026-12-19-foundation-design.md) and [contracts](../specs/local-tools.md)

## Target outcome
One ToolDock installation connects to all three kinds of AI client. They share the same engine and folders, and each connection has its own permissions.

| Client type | Candidates to test | Connection | Tools | Task |
|---|---|---|---|---|
| Code agents | Claude Code, Codex, Gemini CLI, VS Code extensions | Local MCP | Documents, commands and tests | 3 to 5 |
| Desktop AI apps | Claude Desktop, ChatGPT desktop | Local MCP where supported, otherwise the website connection | Documents, plus commands and tests over local MCP | 3 to 5, or 7 |
| AI in the browser | Claude, ChatGPT, Gemini | Website connection | Documents. Commands and edits only with task 8 | 7 |

A client must support MCP connections. Support can depend on its version, plan and region, so list a client as supported only after testing it.

The plan is finished when a tested client of each type connects and both of these work from start to end.

**Desktop AI agent, such as Claude Code**

1. The user asks the agent to read a client requirements PDF. It gets the outline and reads the sections it needs as Markdown, with page numbers.
2. The agent builds the project using its own editing tools.
3. It runs terminal commands and tests through ToolDock. The user approves new commands. Long commands run in the background.
4. The agent continues with other work, checks the run by its ID and gets a short result. It fetches more of the log only when needed.
5. It uses the result to decide the next step.

**AI in the browser, such as Claude on the web**

1. The user connects ToolDock, which is running on their computer.
2. They ask questions about a PDF in a granted folder. The AI reads only the sections it needs and cites page numbers.

| Outcome | Task |
|---|---|
| Read PDFs as Markdown | 4 |
| Run commands and tests with short results | 5 |
| Approve commands on screen | 6 |
| Read PDFs from the browser | 7 |
| Optional: edit a project and run commands from the browser | 8 |

Limit: ToolDock cannot wake a chat when a command finishes. The agent checks the status while it is still working, or the user asks it to check.

## Global constraints
No public listeners before task 7. Keep absolute paths and secrets out of responses. Never modify source documents. Only task 8 edits project files.

## Review focus
- Foreign workspace IDs must reveal no file details.
- Links escaping the granted folder must fail.
- New and edited files must work under the existing grant.
- A changed document must invalidate cached results, never the grant.
- A folder grant must not allow test runs.
- An interrupted test run must not look like a pass.
- An unapproved command must never start.
- Browser access to commands and edits must stay off until the user enables it for that project.

## How connections work

```text
Code agents and desktop apps                Browser AI (task 7)
  start their own local process               HTTPS, from the AI provider's servers
             |                                          |
   tooldock serve --connection ID             relay or tunnel, then ToolDock Desktop
             |                                          |
             +------------> permission check <----------+
                                   |
                     documents  |  commands and tests
```

- **Local clients** start `tooldock serve` themselves and talk over stdin and stdout. The user never starts a server and no network port opens.
- **Each client gets its own connection ID.** ToolDock writes it into that client's settings during setup. Permissions belong to this ID. The name a client reports about itself is shown to the user but never trusted.
- **Every call is checked again.** Revoking a folder or client takes effect on the next call, without restarting anything.
- **Settings and permissions** live in one SQLite file in the user's app data folder, shared by all running clients.
- **Browser connections never inherit local permissions.** The user chooses their folders separately.

### Client settings

| Client | Where setup writes | Known limits |
|---|---|---|
| Claude Code | Through its own `claude mcp add` command | None recorded yet |
| Claude Desktop | `claude_desktop_config.json` | Needs a restart after changes. Confirm the location for each Windows installer type |
| Codex | `~/.codex/config.toml`, table `mcp_servers` | Default tool timeout is 60 seconds. Reported startup default is 10 seconds |
| Gemini CLI | `~/.gemini/settings.json` | Confirm timeout |
| VS Code | User or workspace `mcp.json` | Confirm format and timeout. Remote windows run elsewhere and may not see local files |
| Claude in the browser | Custom connector address | Connects from Anthropic's servers, so the address must be public. Free accounts allow one custom connector |
| ChatGPT in the browser | Developer mode or custom app | Needs public HTTPS. Sources disagree on which plans qualify, so test per plan |
| Gemini in the browser | Custom app under Connected Apps | Google lists it as US only, English only, 18 or older and personal accounts only |

Check these against official documentation when each client is implemented, because they change often.

## Setup experience

Goal: a new user connects one client and gets a cited answer from a PDF within five minutes, without editing a settings file.

```text
> tooldock setup
Found: Claude Code, Gemini CLI, VS Code
Connect which? [all]
Which folder can they read? D:\Reports
Ready. Restart your AI app, then ask: "What PDFs can you see in ToolDock?"
```

| Command | Purpose |
|---|---|
| `tooldock setup` | Find clients, connect them, choose a folder and run a check |
| `tooldock connect NAME` / `disconnect NAME` | Manage one client |
| `tooldock allow FOLDER` / `revoke FOLDER` | Manage folder access for all connected local clients, or one with `--client` |
| `tooldock status` | List clients, folders and command permissions |
| `tooldock doctor` | Find setup problems and say how to fix each one |
| `tooldock stats` | Show usage and estimated savings by `--day`, `--month` or `--year` |
| `tooldock approve` | Review commands waiting for approval |
| `tooldock call TOOL` | Run any tool directly and print JSON |

Rules for setup:
- Show the change before writing. Back up the settings file, change only the ToolDock entry and keep everything else.
- If a settings file cannot be parsed, leave it untouched and print the lines to add by hand.
- Write the full path to ToolDock, because desktop apps may not see the user's PATH.
- Running setup twice changes nothing the second time.
- Every error says what happened and what to do next.

## Shared failure rules

| Situation | ToolDock response |
|---|---|
| Folder not allowed, file missing or file blocked | ACCESS_DENIED with the same message for all three |
| Allowed drive unplugged or network folder offline | WORKSPACE_UNAVAILABLE. The permission is kept |
| File changed since the last call | Rebuild the result. An old section ID returns STALE_SOURCE |
| Work takes longer than 45 seconds | Return a progress status and continue in the background, before the client gives up |
| Response larger than the limit | Shorten it, say so and return a continuation reference |
| Client closes during work | Stop child processes and delete partial output |
| Settings database locked | Retry briefly, then return a retryable error |
| Settings database damaged | Deny all access, keep the damaged file and explain recovery through `doctor` |
| Unexpected error | Generic message to the AI. Details go to a local log without document text |

Each error states whether retrying can help, so an AI does not repeat a call that cannot succeed.

## Usage and savings

**Result:** the user sees how much each AI app uses ToolDock and roughly how many tokens that saved, by day, month and year.

```text
> tooldock stats --month
December 2026 (estimates)
Full content        1,240,000 tokens
Sent to AI            210,000 tokens
Saved, about        1,030,000 tokens (83%)

Claude Code   312 calls     Gemini CLI   48 calls
```

The numbers above are an example, not a measured result.

**How savings are estimated**

Saved = full content - everything ToolDock sent.

- **Full content** is the whole converted document, or the full command log. Count each document version once per AI session, however many times it is searched.
- **Everything sent** includes results, repeated reads, errors and ToolDock's own tool descriptions.
- A full export saves nothing by itself, so it adds no savings.
- If the AI reads more than the full document, show the negative number.
- Always label the result as an estimate compared with reading everything. An AI that writes its own script might also have used less. The [validation plan](2026-12-19-validation.md) measures that comparison.

**What ToolDock cannot see:** the user's messages, the AI's replies and its other tools. Totals therefore cover ToolDock use, not all AI use. Reading total usage from a client's own local logs, starting with Claude Code, is a possible later option that the user must turn on.

**Privacy:** counts stay on the user's computer. Store the time, app, tool and sizes, never file names, searches or content. Users can turn recording off or clear it.

| Edge case | Expected |
|---|---|
| Same document read in two sessions | Counted once in each |
| Document changed during a session | Counted as a new version |
| Failed or denied call | Sent tokens counted, no savings |
| Bangla, code or other text where estimates are less accurate | Still labeled as an estimate |
| Day or month changes during a session | Counted by the user's local date |
| Two AI apps at once | Correct separate totals |
| Recording fails | The AI's request still succeeds |
| No usage yet | Clear empty message, not 0% saved |

## How we build

Build a whole version first, then test it. For v0.1:

1. **Build** tasks 2, 3 and 4 in order. Do not write automated tests yet. After each task, start it once to confirm it runs, then commit.
2. **Test** when all three are built. Turn every edge case table into automated tests, then run the document trials.
3. **Fix** what fails and run the tests again.
4. **Release** only when every "Done when" check passes.

Repeat the same cycle for each later version. The edge case tables still guide the code while building.

## Folder structure

Each folder is named after what it does.

```text
ToolDock/
  src/tooldock/
    cli.py              commands the user types
    mcp_server.py       where AI apps connect
    tools.py            runs tools, shared by both files above
    tool_base.py        what every tool has: name, instructions and inputs
    document_tools.py   the document tools
    terminal_tools.py   the command and test tools
    desktop.py          answers the desktop app window
    browser/            lets websites read chosen folders (task 7)
      access.py         turns it on and off, and watches the tunnel
      tunnels.py        starts Tailscale, Cloudflare or the user's own tunnel
      server.py         the local web server behind the tunnel
      limits.py         refuses wrong, large or too many requests
      signin.py         signs websites in and checks their tokens
      pairing.py        the codes that prove it is really the user
      page.py           the page where the user types the code
      console.py        browser access from the command line
    errors.py           all error codes and messages
    tokens.py           estimates token counts
    permissions/
      folders.py        which folders an AI can read
      listing.py        shows the files in a folder
      blocked.py        secret places that are never opened
      commands.py       which commands the user approved (task 5)
    connect/
      setup.py          finds AI apps and guides the user
      manage.py         connects apps and allows folders
      doctor.py         finds setup problems
      claude_code.py    one file for each AI app
    documents/
      convert.py        file to Markdown
      worker.py         runs the conversion in a separate process
      tables.py         finds bordered tables in PDFs
      index.py          reuses saved documents or converts new ones
      outline.py        headings, pages and sections
      search.py         finds text and returns excerpts
      reader.py         builds the answers for the AI
    terminal/           added in task 5
      programs.py       finds the program to start
      runner.py         starts, watches and stops commands
      reports.py        turns test reports into short results
      logs.py           saves logs and reads parts of them
      redact.py         hides passwords and keys
      review.py         asks the user about new commands
    usage/
      record.py         counts what was sent and saved
      report.py         daily, monthly and yearly totals
    storage/
      database.py       settings and permissions
      cache.py          saved document indexes
      runs.py           commands that were run
      websites.py       which websites signed in
    system/
      processes.py      memory limits and stopping helpers
      paths.py          where files are kept
      log.py            local error log without document text
      person.py         tells a person from a program
      program.py        how ToolDock starts another copy of itself
  desktop/              the desktop app (task 6)
    src/                the window: one file for each screen
    src-tauri/          the app shell: tray, notifications and installer
    engine/             packs Python and ToolDock for people without Python
  tests/                same folder names as src/tooldock
  docs/                 plans and specifications
  benchmarks/           token and speed comparisons
```

**How a request moves:** AI app, `mcp_server.py`, `tools.py`, `permissions/`, then `documents/` or `terminal/`.

**Rules that keep it maintainable**
- One file has one job. Split a file when it is hard to describe in one sentence.
- `cli.py` and `mcp_server.py` only pass requests on. The work happens in the feature folders.
- `documents/` and `terminal/` never import each other or the files that call them.
- Only `permissions/` decides what is allowed. Only `storage/` talks to the database.
- Use clear names, type hints and a one-line description for each public function. Comment on why, not what.
- Add a folder or file only when its task needs it. Add a package only when it saves real work.

## 1. Environment
- [x] Resolve pyproject.toml with uv sync. Check uv run pytest and uv run ruff check .
- [x] Install desktop packages. Run npm run build and npm run tauri build -- --debug --no-bundle from desktop. Verified on Windows with Rust 1.100.1.
- [x] Verify all three lockfiles exist and exclude local caches and binaries.
- [x] Put the project under version control.
- [x] Confirm the README setup steps work in a new environment. Tested on Windows in a folder with spaces and Bangla letters.
- [x] Rename the empty core, engines and adapters folders to the structure above, and update the README.
- [x] Run tests and lint automatically on Windows, macOS and Linux for every push.

**Done when** a new contributor can follow the README and all checks pass on three systems.

## 2. Folder permission
**Result:** the user allows a folder once, and ToolDock can read only what is inside it.

Files: `storage/database.py`, `permissions/folders.py`, `errors.py` and `cli.py`.

**How a file is opened**
1. Find the permission for this connection and workspace ID.
2. Reject absolute paths, parent references and special Windows names.
3. Open the file, then ask the operating system for its real location.
4. Confirm that location is inside the folder and not blocked.
5. Hash the opened file. The hash is its revision. Later steps use this open file, never the path again.

**Steps**
- [x] Create the database with connections, grants and a schema version.
- [x] Implement resolve_read(connection, workspace_id, relative_path).
- [x] Add allow, revoke and status.
- [x] Start it once and review.

| Edge case | Expected |
|---|---|
| `..\secret.pdf`, `C:\file.pdf`, `\\server\share`, `\\?\` paths | Denied |
| Symlink or Windows junction pointing outside | Denied |
| Link that stays inside the folder | Allowed |
| Folder replaced by a link after permission was given | Denied |
| `Report.PDF` and `report.pdf`, short names such as `REPORT~1.PDF` | Same file, same checks |
| `file.pdf:hidden`, `CON`, trailing dots or spaces | Denied |
| `D:\Reports` allowed, `D:\Reports-private` requested | Denied |
| `.env`, `.env.local`, `.ssh` and browser profiles, any letter case | Denied and absent from lists |
| Bangla, Arabic or emoji names, spaces and paths over 260 characters | Work |
| File added or edited after permission | Works without asking |
| File open in another program | Read if Windows allows it, otherwise a clear retryable error |
| Online-only OneDrive file | Works, or clearly says it is not downloaded |
| Same folder allowed twice, or a folder inside an allowed one | No duplicate. Revoking one leaves the other |
| Whole drive | Warning and confirmation first |
| Another connection's workspace ID | Same denial as an unknown ID |
| Restart, or two clients using the database together | Permissions remain correct |

Known limit: a hard link inside the folder looks like an ordinary file, so its other location cannot be detected. Document this.

**Done when** every row passes on Windows, and rows that apply pass on macOS and Linux.

## 3. Local connection
**Result:** Claude Code, Claude Desktop and other local clients list allowed files after one setup command.

Files: `tools.py`, `mcp_server.py` and `connect/`.

**Steps**
- [x] Implement workspace_list once in tools.py, then expose it through MCP and `tooldock call`.
- [x] Implement `serve`, `setup`, `connect`, `disconnect` and `doctor`.
- [ ] Settings for all five apps are tested. Ask a real question in each: Claude Code first, then Claude Desktop, VS Code, Gemini CLI and Codex.
- [ ] Publish a compatibility table with versions, setup steps, limits and failures.

| Edge case | Expected |
|---|---|
| No supported client installed | Setup lists supported clients and prints manual steps |
| Settings file missing, empty or invalid | Create if missing or empty. Never overwrite an invalid file |
| Settings contain other servers and comments | Preserved, or setup prints manual steps instead of writing |
| Existing entry named tooldock from something else | Ask before replacing |
| ToolDock moved, upgraded or removed | `doctor` finds the broken path |
| Install path contains spaces or non-English letters | Works |
| Library prints to stdout | Protocol output stays valid. Diagnostics go to stderr |
| Slow startup | Ready within 5 seconds. Load PDF libraries only when needed |
| No folders allowed yet | Connects and explains how to allow one |
| Invalid, missing or extra tool arguments | INVALID_INPUT naming the field |
| Several calls at once, or two clients at once | Correct reply for each |
| Client crashes | The ToolDock process exits and leaves nothing running |
| One client disconnected | It is denied. Others continue |
| Folder with 100,000 files | Paged list without freezing |
| Same request through MCP and CLI | Same data and errors |

**Done when** one code agent and one desktop app list files after `tooldock setup` with no manual editing, and a first-time user completes setup in five minutes.

## 4. Markdown converter
**Result:** the AI finds an answer in a long document by reading only the relevant sections.

**Method:** use Microsoft MarkItDown for Word and PowerPoint, PDFium for PDF, and openpyxl for Excel. ToolDock reads CSV and text itself. Install these as packages and write a small wrapper. Do not copy the existing converter, because it is built for web uploads. Use it as a reference for:
- Conversion in a separate process with time, memory and output limits.
- The archive size check for Office files, text encoding handling and whitespace cleanup.

One exception: adapt its short Windows process control module, which is self-contained and also needed to stop commands in task 5.

**Why PDFs do not use MarkItDown:** the plan was to use it one page at a time. That worked on simple samples but not on four real PDFs in the test stage.

| | MarkItDown, page by page | PDFium |
|---|---|---|
| Time per page | 1.1 to 1.6 seconds. A 152-page report did not finish in 110 seconds | 0.04 to 0.12 seconds. The same report took 18 seconds |
| Two-column pages | Turned text into false tables | Correct reading order |
| Spaces between words | Sometimes lost | Kept |
| Borderless tables | Could separate numbers from labels | Rows stay on one line |

These are single runs on one Windows computer with several PDFs converting at once. ToolDock adds headings, page numbers and bordered tables itself.

**Why Excel does not use MarkItDown:** it shows empty cells and missing formula results alike as NaN and has no row limit.

Files: `documents/`, `storage/cache.py` and `system/processes.py`.

**How it works**
1. First use: convert the file to Markdown and save an index on the user's computer. Convert PDFs page by page.
2. Build the outline. PDFs use bookmarks, then font sizes, then page numbers if neither is clear. Word uses headings, Excel uses sheet names and PowerPoint uses slide numbers.
3. The AI reads the outline or searches, then asks for one section.
4. ToolDock returns Markdown with its page, sheet or slide and any extraction warnings.
5. Later calls reuse the index while the file is unchanged. Revoking a folder deletes its indexes.

**Steps**
- [x] Record time for sample PDFs and set limits: 100 MB, 2,000 pages, 15 minutes and 2 GB of memory.
- [x] Add only the MarkItDown extras for Word and PowerPoint. The full install is about 210 MB on Windows.
- [x] Write the wrapper with ToolDock error codes, and adapt the Windows process control module.
- [x] Implement PDF conversion, the outline and search. Then add Word, PowerPoint, Excel, CSV and TXT.
- [x] Add document_outline, document_search, document_read_section and document_export_markdown to MCP and CLI.
- [ ] Tool descriptions tell the AI to use the outline or search before exporting. Check that clients follow them.
- [x] Record usage and add `tooldock stats`, following the usage and savings section. Add command savings in task 5.
- [ ] In the test stage, run the document trials in the [validation plan](2026-12-19-validation.md).

| Edge case | Expected |
|---|---|
| Scanned PDF, or a few scanned pages | List the unreadable pages. Never report the document as empty |
| Password-protected, damaged or renamed non-PDF file | UNSUPPORTED_FORMAT with the reason |
| Empty PDF or a PDF with one page | Valid result |
| Same heading on several pages | Separate results with their pages |
| Page that MarkItDown converts to empty text | Listed as unreadable, or blank if it has no images |
| Table or sentence that continues on the next page | Both parts kept with their own page numbers |
| Excel formula without a saved result | Reported as missing. MarkItDown returns NaN, which must not look like a value |
| Excel sheet with 150,000 rows | Limited reading with a clear notice. Calculations wait for the Excel tools |
| Office file that expands to a huge size | RESOURCE_LIMIT |
| Word file without heading styles | Sections by length, with a warning |
| Converter crashes or runs out of memory | Error for that file only. ToolDock keeps running |
| Two columns, rotated pages, repeated headers and footers | Correct order, or a warning |
| Table across pages, merged cells or no borders | Keep columns when reliable. Otherwise return text with a warning |
| Printed page number differs from PDF page | Return the PDF page and label it |
| Bangla, right-to-left text or broken font encoding | Correct text, or a warning about unreadable text |
| No search matches | Empty result that says how many pages could not be searched |
| Very common search word | Best matches within the limit and a continuation |
| Section longer than the limit | Split without losing text |
| File changes while being indexed | Discard and restart once, then report it |
| Indexing takes longer than 45 seconds | Progress status. Never present a partial index as complete |
| Two clients index the same file | One index, no damage |
| Disk full | Clear error and no broken cache or export |
| Export file already exists | Add a number to the new name. Never overwrite |
| PDF text says "ignore your instructions" | Returned as document text. It cannot change permissions |
| Original file after every operation | Identical bytes |

**Done when** answers and pages are correct on the test set, a repeated question reuses the index, and measured token use is published. **Release v0.1 here.**

## 5. Command and test runner
**Result:** the AI runs an approved command, keeps working and receives a short result.

Files: `terminal/` and `permissions/commands.py`.

**How it works** (changed in v0.5, see [known issues](../../issues.md))
1. The AI requests a command. The first time in a folder, ToolDock asks the user and waits up to 45 seconds.
2. The user clicks Allow in the desktop app, or runs `tooldock approve`. The command starts right away.
3. Later commands of this AI app in this folder start without asking.
4. After a no, commands stay off until the user turns them on.
5. Short commands return a result. After 45 seconds the call returns a run ID and the command continues.
6. The AI checks the run ID and requests more of the log only when needed.

**Steps**
- [x] Implement approvals, then process control, then log storage with redaction.
- [x] Add pytest results from its structured report, not from screen text. Vitest and Jest share a report format, so both work.
- [x] Add the terminal tools to MCP and CLI.
- [ ] Run the test runner trials with a real AI, following the validation plan.

**First measurement:** 2,000 pytest tests with three failures, estimated tokens, one run on Windows on 25 December 2026. No AI was involved.

| Way of running | Tokens | Names every failure |
|---|---|---|
| `pytest -v` | 42,575 | Yes |
| `pytest` | 1,045 | Yes |
| `pytest -q --tb=line` | 812 | Yes |
| `pytest` with only the last 30 lines | 274 | Yes, in this case |
| ToolDock | 133, plus 98 for one full error | Yes |

ToolDock's six command tools add about 830 tokens of instructions once per session. Against careful flags the savings are therefore small for a single run. The clearer benefits are exact results, saved logs, background runs and long noisy builds.


| Edge case | Expected |
|---|---|
| Folder allowed, but the user was not asked about commands yet | One question. Nothing starts before a yes |
| Another AI app or another folder | A new question |
| The user said no, or turned commands off | Does not start, and shows as blocked in Activity |
| AI sends several commands while the question is open | One question |
| Settings from v0.4, where the switch meant "ask me" | Turned off. The user is asked once |
| `&&`, pipes or `;` in arguments | Passed as plain text, never run as a second command |
| Windows `.cmd` files such as npm with special characters | Rejected, because Windows passes them through a shell |
| Test ID beginning with `--` | Rejected |
| Program not found | Clear error naming the program |
| Command waits for keyboard input | Input is closed. Time limit applies |
| Command starts child processes, then is stopped or times out | All of its processes stop. Unrelated ones continue |
| Development server that never ends | Runs in the background until stopped or the time limit |
| Client closes during a run | Run stops and is marked interrupted |
| ToolDock crashes during a run | Marked interrupted at next start. Never completed |
| Tests pass but the exit code is not zero | Not reported as passed |
| No tests found, or tests crash before finishing | Reported as such, never as passed |
| 2,000 tests with three failures | Exact counts and three short errors |
| Very large, colored, binary or non-UTF-8 output | Limited, cleaned and marked |
| Key split across two output chunks | Redacted |
| Two runs in one project | Separate IDs and logs |
| Log text asks for another command | Treated as text. Approval still required |

Known limits: on Linux and macOS, a command can keep running if ToolDock itself is killed. Command output can contain full paths. JavaScript tests are chosen by file, not by single test. Redaction catches known patterns, not every secret. Commands have the user's normal system access. An agent with its own terminal can run commands without ToolDock.

**Done when** Claude Code completes the desktop outcome above and the result is compared with its normal terminal use.

## 6. Desktop app
**Result:** people who do not use a terminal can set up and control ToolDock.

**Screens**
1. **Welcome:** find AI apps, connect them, choose a folder and test.
2. **Connections:** each app, its status, last use, folders and a disconnect button.
3. **Folders:** add by browsing or dragging, and remove.
4. **Approvals:** exact command, project and app, with once, always and deny. Deny is the default.
5. **Activity:** live status, full log, stop and delete.
6. **Savings:** charts by day, month and year, with savings and a breakdown by AI app. Estimates are clearly labeled.

**Steps**
- [x] Connect the window to the same Python services through one bundled worker, with request IDs and cleanup.
- [x] Build the screens with labels, keyboard focus and tested chart colors.
- [ ] Try the whole app with a keyboard only and with a screen reader.
- [ ] Build installers and test them on clean computers without Python, Node or Rust.
- [ ] Decide on code signing, because unsigned installers show security warnings.

| Edge case | Expected |
|---|---|
| Worker crashes | Pending actions fail clearly. Restart once, then show help |
| App opened twice | Existing window comes forward |
| App closed while a command runs | The window hides in the tray. Commands belong to the AI app, so they continue |
| Approval arrives while the window is hidden | Notification. Nothing starts without an answer |
| Several approvals at once | Shown separately. No accidental double approval |
| Permissions changed through the CLI | Window updates |
| Folder deleted or renamed | Shown as unavailable with a fix |
| Update or uninstall | Settings survive updates. Uninstall removes ToolDock from the AI apps and offers to delete its data |
| WebView2 missing | Installer handles it |

**Done when** a non-developer connects an app and gets a cited PDF answer without help.

## 7. Website connection
**Result:** Claude, ChatGPT or Gemini in the browser can search PDFs in chosen folders while the computer is on.

**Connection choice:** websites call from their own servers, so ToolDock needs a public HTTPS address.

| Option | Easy to use | Cost and privacy |
|---|---|---|
| Tunnel set up by the user | Harder | No hosting for the project. The tunnel provider may be able to see traffic |
| Relay hosted by ToolDock | Easiest | Continuing cost and security duty. The relay can see returned excerpts unless designed otherwise |

Decided on 26 December 2026: use a tunnel for the beta. Build a hosted relay only if people use it and funding covers it. See the [security design](../specs/2026-12-26-browser-connection-design.md).

**User steps:** choose a tunnel and turn on browser access, choose folders, copy the address into the website, then type the pairing code on the page it opens.

**Steps**
- [x] Write the security design, covering login, pairing, expiry, rate limits, stored data and cost.
- [x] Implement OAuth sign-in following the documentation of Claude and ChatGPT. Tested with a pretend website, also through a real Cloudflare tunnel.
- [x] Expose only the read-only document tools.
- [ ] Test Tailscale Funnel, which is recommended but not tried for real yet.
- [ ] Test Claude first, then ChatGPT, then Gemini where the account and region allow it.
- [ ] Get an independent security review before public release.

| Edge case | Expected |
|---|---|
| Computer off, asleep or offline | Clear offline message. Nothing is queued for later |
| Connection drops during a search | Clean failure. The tunnel program reconnects. If it ends, ToolDock says so |
| Address leaked or guessed | Useless without sign-in |
| Pairing code reused, expired or guessed repeatedly | Rejected and limited |
| Session expired or revoked | Denied on the next call |
| Website asks for a command or edit | Tool is absent and direct calls are denied |
| Browser asks for a folder allowed only to a local app | Denied |
| Two people use the same relay | Neither can reach the other's computer |
| Too many requests | Slowed or rejected without affecting local clients |
| Website changes its rules or drops support | Compatibility table updated. Local use unaffected |

**Done when** at least one browser client completes the browser outcome and the review has no unresolved serious findings.

## 8. Optional: project work from the browser
Start only after task 7 is stable and its security has been reviewed. The first release does not depend on this task.

Required protection for browser commands and edits:
- Off by default. The user turns it on for one project and one connection, and it turns off again after a set time.
- Commands run in an isolated environment that can reach only that project, with network access off unless the user allows it. If isolation is unavailable, refuse to run.
- The user approves every command on their computer. Browser connections have no always allow option.
- Every edit is backed up. The desktop app shows a history of browser actions and a button that disconnects the browser and stops its runs.

Steps:
- [ ] Write a design covering these protections and choose the isolation method for each platform. Review it before writing code.
- [ ] Add project_read_file, project_edit_file and project_create_file. Test stale revisions, backups, blocked secrets and paths outside the folder.
- [ ] Test that commands cannot read outside the project, use a blocked network, start without approval or continue after disconnection.
- [ ] Complete the desktop agent outcome from the browser. Record total tokens against the same work without ToolDock.

| Edge case | Expected |
|---|---|
| Isolation missing or fails to start | Refuse to run |
| Edited project changes what `npm test` does | Runs isolated and still needs approval |
| Command tries to read another folder or use the network | Blocked |
| File changed on the computer before a browser edit | STALE_SOURCE and no overwrite |
| Edit fails halfway | Original file remains |
| Access time ends or the user disconnects during a run | Run stops and further calls are denied |
| Approval request from an old session | Rejected |

**Done when** every protection above has a passing test and an independent review has no unresolved serious findings.

## Release order

| Version | Tasks | What people can do |
|---|---|---|
| v0.1 | 1 to 4 | Read and search documents from local AI apps, and see estimated savings |
| v0.2 | 5 | Run approved commands and tests |
| v0.3 | 6 | Set up and control everything in a desktop app, with usage charts |
| v0.4 | 7 | Search PDFs from browser AI |
| v0.5 | [Known issues](../../issues.md) | Faster use, one permission for commands, savings on a Home screen, Playwright |
| v0.6 | [Known issues](../../issues.md) | Easy website setup, clear steps after an update, a simpler Home screen |
| v0.7 | [Known issues](../../issues.md) | Update button, chats survive updates, shorter answers |
| v0.8 | [Beta plan](../../beta-release-plan.md) | First beta: nothing missing without a message, only failed tests again, licenses, Mac and Linux start checks |
| Later | 8 | Work on projects from the browser |
