# Known issues

Problems we found while using ToolDock.

**Rule for every fix:** use simple words in the app. A new user should always know what a button will do.

| # | Problem | Priority | Status |
|---|---|---|---|
| 1 | The app says "Connected" too early | Medium | Fixed in v0.5 |
| 2 | Setup picks every AI app for you | High | Fixed in v0.5 |
| 3 | The app does not say which account is used | Low | Fixed in v0.6 |
| 4 | "Last used today" can be wrong | Medium | Fixed in v0.5 |
| 5 | The name "VS Code" is not clear | Low | Fixed in v0.6 |
| 6 | The AI may not use ToolDock | Medium | Works in new chats |
| 7 | Setup promises too much about privacy | High | Fixed in v0.5 |
| 8 | The app does not tell you when a command is blocked | High | Fixed in v0.5 |
| 9 | Savings can show a loss | High | Fixed in v0.5 |
| 10 | The list of files is too long | Medium | Fixed in v0.5 |
| 11 | ToolDock asks for approval too many times | High | Fixed in v0.5 |
| 12 | After you approve, nothing starts | High | Fixed in v0.5 |
| 13 | Activity does not show how long a command took or what it saved | High | Fixed in v0.5 |
| 14 | Browser tests (Playwright) have no short result | Medium | Fixed in v0.5 |
| 15 | The AI asks "is it done?" too many times | Medium | Fixed in v0.5 |
| 16 | Codex checks every ToolDock call, which makes it slow | High | Fixed in v0.5 |
| 17 | ToolDock misses some test commands | Medium | Fixed in v0.5 |
| 18 | ToolDock does not compare two test runs | Low | Fixed in v0.6 |
| 19 | Users cannot easily see how much ToolDock helps them | High | Fixed in v0.5 |
| 20 | An update disconnects the AI apps | High | Fixed in v0.5.1 |
| 21 | Open chats stop working after an update, and the message is not clear enough | High | Fixed in v0.6 |
| 22 | The main card on Home is hard to understand | High | Fixed in v0.6 |
| 23 | The Approvals page is not needed anymore | Medium | Fixed in v0.6 |
| 24 | Websites are too hard to set up for people who are not technical | High | Test again |
| 25 | Tests started through PowerShell have no short result | Medium | Fixed in v0.6 |
| 26 | Updating takes too many steps | High | Test again |
| 27 | Users must restart their AI apps after every update | High | Test again |
| 28 | The restart message names only some AI apps | Medium | Fixed in v0.7 |
| 29 | Commands with a short output cost more with ToolDock | Medium | Fixed in v0.7 |
| 30 | ToolDock does not start in some Codex chats, and nobody tells the user | High | Fixed in v0.7 |
| 31 | Scripts with several steps have no short test result | High | Fixed in v0.8 |
| 32 | Long tests are stopped after 10 minutes | High | Fixed in v0.8 |
| 33 | ToolDock does not say when parts of a Word or PowerPoint file are missing | High | Fixed in v0.8 |
| 34 | Excel shows 25% as 0.25 | Medium | Fixed in v0.8 |
| 35 | The app does not include the licenses of its packages | High | Fixed in v0.8 |
| 36 | Nobody has opened the Mac or Linux app yet | High | Test again |
| 37 | After every fix, the AI runs all tests again | High | Fixed in v0.8 |
| 38 | Excel amounts can look 100 times too big | High | Fixed in v0.8.1 |
| 39 | Words in Bangla and Hindi PDFs are not found | High | Partly fixed in v0.8.1 |
| 40 | Pictures next to text in a PDF are left out without a message | High | Fixed in v0.8.1 |
| 41 | Home shows a very small amount of money, which looks like ToolDock does not help | Medium | Fixed, not released yet |
| 42 | `git log` loses the newest commits, and `git diff` shows only the end | High | Fixed, not released yet |
| 43 | A short output such as `git status` costs more with ToolDock than without it | Medium | Fixed, not released yet |
| 44 | A search with a whole question finds fewer pages | High | Fixed, not released yet |
| 45 | ToolDock cannot search all documents of a folder at once | Medium | Fixed, not released yet |

Found on 2026-12-27 in v0.4.0 on Windows 11.

**Test again** means that the fix is built and tested, but a real AI app must still show that it helps.
Some fixes are a little different from the plan below:

- **Issue 9:** The tool list went from 1,625 to about 1,200 tokens. The command tools stay in the list even when commands are off,
  because the AI needs them to ask the first time.
- **Issue 14 and 17:** There is now one tool for commands and tests. It finds out by itself if a command runs tests.
- **Issue 15:** Now the AI is told to use the background only for servers.
- **Issue 21:** ToolDock cannot see if an AI is still working, so it always says that a restart stops that work.
- **Issue 24:** "Try it now" is tested with Cloudflare. Installing Tailscale and signing in are tested only with a stand-in program.
  Nobody has connected the real Claude, ChatGPT or Gemini website yet. The app shows steps in words, without pictures.

- **Issue 26:** The button works only after the first release is on GitHub, so nobody has used it for a real update yet.
- **Issue 27:** The helper also remembers the list of tools. So ToolDock is ready for the AI at once, even on a slow computer.
- **Issue 28:** This message now appears only when the helper changed. Other updates need no restart.
- **Issue 30:** Claude Code, Gemini CLI and VS Code start ToolDock in their own way and were not changed.

**Measured after the fixes, with our own test program and no real AI:**

| What | v0.4 | v0.5 |
|---|---|---|
| Tool list | 1,625 tokens | 1,198 tokens |
| File list of the same real folder | 2,375 tokens | 496 tokens |
| Answer for a test run that passed | about 50 tokens | about 35 tokens |
| Tools that Codex can use without a check | 0 of 11 | 7 of 10 |

**Measured with Codex on the same real project:**

| Codex session | v0.4 | v0.5 |
|---|---|---|
| Sent to AI | 18,119 tokens | 2,629 tokens |
| Full size | 30,363 tokens | 10,396 tokens |
| Saved | 40% | 75% |
| Safety checks by Codex | 41, about 3 minutes | 5, about 17 seconds |

The two sessions were not exactly the same work. In v0.5, Codex was told to use only ToolDock, so issue 6 still needs a test.

ToolDock does not save tokens for quiet commands. When we ran our own tests with `pytest -q`, the full output was only 2 lines.
There, ToolDock used more tokens than it saved. It helps with long output: browser tests, builds, failures and documents.

## 1. The app says "Connected" too early

**Problem:** The app says "Connected" right after setup, even if the AI app has never opened ToolDock.
If something goes wrong, the user will not know.

**Fix:** Say "Added. Now open Codex." first. Say "Connected" after Codex has opened ToolDock.

**Code:** `src/tooldock/desktop.py`, `desktop/src/screens/Apps.tsx`

## 2. Setup picks every AI app for you

**Problem:** Setup ticks every AI app it finds. One click connects them all, and they can all read the folder you chose.
Users may not notice.

**Fix:** Tick nothing at the start. Before the click, show what will happen: "Codex can read D:\Work".

**Code:** `desktop/src/screens/Welcome.tsx`

## 3. The app does not say which account is used

**Problem:** Users may ask "Which account is this connected to?" The app does not answer.
ToolDock connects to the AI app, not to an account. What the AI reads goes to the account signed in to that app.

**Fix:** Add one line to the AI apps screen: "ToolDock uses the account you are signed in to in each app."

**Code:** `desktop/src/screens/Apps.tsx`

## 4. "Last used today" can be wrong

**Problem:** The app says "Last used today" when an AI app only opens ToolDock and does nothing with it.
This also adds about 1,625 tokens to Savings each time.

**Fix:** Change "Last used" only when the AI really uses a tool. Decide if just opening ToolDock should count in Savings.

**Code:** `src/tooldock/mcp_server.py`, `src/tooldock/storage/database.py`

## 5. The name "VS Code" is not clear

**Problem:** VS Code can have many AI tools inside it. "VS Code" in ToolDock means only its own AI chat.
The Codex extension uses the "Codex" row. The Claude Code extension should use the "Claude Code" row, but we have not tested it.

**Fix:** Change the name to "VS Code chat".

**Code:** `src/tooldock/connect/vscode.py`

## 6. The AI may not use ToolDock

**Problem:** Claude Code and Codex can already open files and run commands. They may do that and skip ToolDock.
Then the user saves no tokens.

**Seen:** In our first test, Codex used ToolDock only 3 times: to list files, to search one document, and to try a command.
Commands were off (see issue 8), so it did the rest of the work, and ran the tests, in its own terminal.

**Test with v0.7:** Codex knew about ToolDock this time. We asked "run tests of this folder" in an old, long chat.
Codex first looked at the project files with its own terminal. We stopped it after 37 seconds, before it ran a test.
So we do not know yet which one it would have used for the tests. Later it said that it had missed the instruction.

**New chat with v0.7:** We asked "run all tests in this project" and did not say "ToolDock". Codex used ToolDock for every command
from the first seconds, for the tests and also for searching the project. There was no rule file for it.
This was one test, and the new chat also used a newer AI model (GPT-6.3 Astra, not GPT-6 Sol).
So the reason can be the new chat, the model, or both.

AI apps show ToolDock's instruction only as one short line in a list of many tools, so it is easy to miss.
The project's own `AGENTS.md` also said `pytest -v`, which points to the terminal.

**Better fix:** Add an optional switch in ToolDock: "Tell my AI to use ToolDock". It writes two lines into the file that the AI reads
at the start of each chat (`AGENTS.md` for Codex, `CLAUDE.md` for Claude Code, `GEMINI.md` for Gemini CLI):

> Use ToolDock (terminal_run) to run tests, builds and other commands with long output.
> Use ToolDock to search PDF, Office and other long documents.

Show the lines first, ask for a yes, and remove them when the user turns it off. First test by hand if these lines help.

**Next test:** Turn on commands first. Ask 10 normal questions without saying "ToolDock". Count how many times the AI uses it. The goal is 8 of 10.

**Fix:** Fix issue 8 first. If the AI still skips ToolDock, write better instructions for the AI, then ask the same 10 questions again.

**Code:** `src/tooldock/mcp_server.py`, `src/tooldock/document_tools.py`, `src/tooldock/terminal_tools.py`

## 7. Setup promises too much about privacy

**Problem:** Setup says "AI apps see only the folders you choose". This is true only when the AI uses ToolDock.
Apps like Claude Code can still open other files without it. Setup says the same about commands, with the same problem.

**Fix:** Say "With ToolDock, AI apps can read only the folders you choose" and "ToolDock asks you before it runs a new command".
Add: "Some AI apps can also open files without ToolDock."

**Code:** `desktop/src/screens/Welcome.tsx`

## 8. The app does not tell you when a command is blocked

**Problem:** Commands are off until the user turns them on in Folders, and setup does not say this.
When Codex tried to run a command, ToolDock blocked it. Activity stayed empty, so the user did not know why.
The message to the AI also names a terminal command, not the Folders screen.

**Fix:**

- The first time an AI app wants to run a command, ask the user. Issue 11 explains how.
- If the user said no before, show the blocked command in Activity.
- Tell the AI: "Ask the user to open ToolDock, go to Folders, and turn on commands."

**Code:** `src/tooldock/permissions/commands.py`, `desktop/src/screens/Activity.tsx`

## 9. Savings can show a loss

**Problem:** After the first test, Savings said ToolDock sent 6,201 **more** tokens. These are the numbers:

| What | Sent to AI | Full size |
|---|---|---|
| One document search | 164 | 4,505 |
| One list of files | 2,375 | 0 |
| One blocked command | 42 | 0 |
| Tool list, loaded 5 times (4 by Codex, 1 by Claude Code) | 8,125 | 0 |

The search worked well: it sent 96% less. But the tool list was bigger than everything else together.
The real cost may be lower, because some AI apps load the tool list but show the AI only the tools it needs.

**Second test:** Codex also ran 6 commands. Now ToolDock saved tokens. These are the numbers for Codex:

| What | Sent to AI | Full size | Saved |
|---|---|---|---|
| Documents | 273 | 10,723 | 97% |
| Commands and tests | 5,599 | 19,640 | 71% |
| List of files | 2,497 | 0 | |
| Tool list, loaded 6 times | 9,750 | 0 | |
| **Total** | **18,119** | **30,363** | **40%** |

"Full size" means the AI reads every document and log in full. An AI often reads only a part, so the real saving can be lower.

**Goal:** Save at least 40%, with the tool list counted. To prove it, do the same task with and without ToolDock and compare.
Codex told us that a good AI can already filter long output in its own terminal. So ToolDock must be better than that, not only better than reading everything.

**Fix:**

- Make the tool list shorter. Leave out the command tools when commands are off.
- Find out how much of the tool list each AI app really gives to the AI.
- Show two simple numbers: "Saved on documents and tests" and "Cost of using ToolDock".

**Code:** `src/tooldock/tool_base.py`, `src/tooldock/usage/report.py`, `desktop/src/screens/Savings.tsx`

## 10. The list of files is too long

**Problem:** One list of files used 2,375 tokens. It had old copies of the same documents from a hidden folder.

**Fix:** Skip hidden folders unless the AI asks for them. Show a short list first.

**Code:** `src/tooldock/permissions/listing.py`, `src/tooldock/document_tools.py`

## 11. ToolDock asks for approval too many times

**Problem:** The user turns on commands in Folders, and then must still approve every new command in Approvals.
That is two permissions for one thing. In one test, Codex needed 5 more approvals before anything could run.

**Decision:** One permission is enough. ToolDock asks one time for each AI app and folder.

**How it should work:**

1. The AI needs to run a command, so it asks ToolDock.
2. The first time, ToolDock asks the user: "Codex wants to run commands in D:\Work. Allow?"
3. The user clicks "Allow". The command starts right away.
4. Next time, commands run without asking.

**Fix:**

- Change the switch in Folders from "Ask to run commands" to "Run commands". "Allow" turns this switch on.
- If the user already turned the switch on, do not ask at all.
- If the user clicks "Don't allow", the switch stays off. The user can turn it on later in Folders.
- Before the user allows it, say: "Codex can run any command. A command can also change or delete files outside this folder."
- Every command still shows in Activity.
- Another AI app or another folder asks one time too. Websites can never run commands.
- In v0.4 this switch only meant "ask me". After the update, ask one time again. Do not allow everything without telling the user.

This changes rule 4 in `docs/project/local-tools.md`, so update that file too.

**Code:** `src/tooldock/permissions/commands.py`, `src/tooldock/desktop.py`, `desktop/src/screens/Approvals.tsx`, `desktop/src/screens/Folders.tsx`

## 12. After you approve, nothing starts

**Problem:** After the user approves, they must go back to the AI and say "try again".
The AI also tells them to run `tooldock approve` in PowerShell. App users do not need this, and it may not work for them.

**Fix:**

- Wait a short time for the answer. If the user approves, start the command right away.
- If the wait ends, tell the AI: "Ask the user to open ToolDock and go to Approvals. Then try again."

**Code:** `src/tooldock/permissions/commands.py`, `src/tooldock/terminal_tools.py`

## 13. Activity does not show how long a command took or what it saved

**Problem:** Activity shows only when a command started, like "13 min ago". The list does not show how long it took.
It also does not show how many tokens ToolDock saved.

**Fix:** Show all three in the list: "Finished in 37 s · Saved 71% · 13 min ago".
The time and the full size are already saved. ToolDock must also save how much of each run it sent to the AI.
If a result is very small, do not show a saving.

**Code:** `desktop/src/screens/Activity.tsx`, `src/tooldock/storage/runs.py`, `src/tooldock/terminal_tools.py`

## 14. Browser tests (Playwright) have no short result

**Problem:** ToolDock understands pytest, Vitest and Jest. It does not understand Playwright.
So the AI gets a part of the log, not a simple result like "20 passed". One failed run had a log of 8,809 tokens.

**Fix:** Read Playwright results too. Show how many passed, which failed, and the slowest tests.

**Code:** `src/tooldock/terminal/reports.py`, `src/tooldock/terminal_tools.py`

## 15. The AI asks "is it done?" too many times

**Problem:** In the second test, Codex asked for the status 19 times. This used 4,376 tokens, most of what ToolDock sent for commands.
ToolDock can already wait up to 45 seconds for a command. But Codex started every command "in the background", so ToolDock did not wait.
After that, each status request waited only 5 seconds.

**Fix:**

- Tell the AI to use "background" only for servers, not for tests or builds.
- Let a status request wait up to 45 seconds, and answer as soon as the command ends.
- While a command is running, send a very short answer.

**Code:** `src/tooldock/terminal_tools.py`

## 16. Codex checks every ToolDock call, which makes it slow

**Problem:** Codex can use a second AI to check if an action is safe. In our test it checked all 41 ToolDock calls.
Each check took about 4.6 seconds, 3 minutes in total. ToolDock itself answers in less than half a second.

26 of the 41 calls only read something. ToolDock does not tell Codex which tools are read-only.
[OpenAI says](https://developers.openai.com/codex/agent-approvals-security) that Codex uses these labels to decide when to ask.
OpenAI also says that ChatGPT plans do not count these checks in the Codex usage limit.

**Fix:** Label these 7 tools as read-only: list files, outline, search, read section, status, errors and read log.
Do not label the tools that run or stop commands, or save files. Then repeat the test and count the checks.

**Done when:** Codex no longer checks the read-only tools. We have not tested this yet.

**Code:** `src/tooldock/tool_base.py`, `src/tooldock/mcp_server.py`

## 17. ToolDock misses some test commands

**Problem:** ToolDock knows `npm test`, but not other scripts in `package.json` that also run tests, like `npm run check`.
In our test, one of these passed, but ToolDock said "unknown".

**Fix:** For `npm run NAME`, look at what that script runs. If it is Vitest or Jest, show the normal test result.

**Code:** `report_tool` in `src/tooldock/terminal/reports.py`

## 18. ToolDock does not compare two test runs

**Idea from Codex:** After a fix, say what changed: "3 fixed, 1 new failure, 2 still failing".
Then the AI does not need to read both results. Do this after the other issues.

## 19. Users cannot easily see how much ToolDock helps them

**Problem:** The numbers are hidden in the Savings screen, and there is no cost or time.
Users should see the value of ToolDock as soon as they open it.

**Fix:** Add a Home screen and open it first. Show big, simple numbers for today, this month and this year:

| Number | Example | How we get it |
|---|---|---|
| **Tokens saved** | 12,244 (40%) | Full size, minus everything ToolDock sent, with the tool list |
| **Money saved** | About $0.06, if 1 million tokens cost $5 | Tokens saved x the price of the AI model |
| **Command time** | 11 min 39 s in 6 commands | Start and end time of each command |
| **Work done** | 6 commands, 2 document searches | Count of what the AI did |

Show the numbers in other places too:

- **Activity:** time, tokens and money for each command (this includes issue 13). Add document searches to the list, without file names.
- **AI apps:** what each app saved this month.
- **Savings:** the full details and the chart.

**Keep the numbers honest:**

- Say "about". These are estimates.
- Money: ToolDock does not know which AI model is used. Let the user choose a model or type a price.
  Say "at API prices", because users with a monthly plan do not pay for each token.
- Time: show how long commands took. Do not say "time saved" until we measure the same task with and without ToolDock.
- If ToolDock used more tokens than it saved, show that too, and say why.

**Done when:** A new user can open ToolDock and see in 5 seconds how much it helped.

**Code:** new `desktop/src/screens/Home.tsx`, `desktop/src/App.tsx`, `src/tooldock/usage/report.py`, `src/tooldock/desktop.py`

## 20. An update disconnects the AI apps

**Problem:** When we updated from v0.4 to v0.5, ToolDock disconnected every AI app and deleted the list in Activity.
The installer first offers to uninstall the old version. That ran the full uninstall, which is only for users who want to remove ToolDock.
Our tests did not try an update.

**Fix:** The uninstaller now sees that it is part of an update, and keeps the connections, folders and history.
GitHub now tests an update for every change.

**The first update to v0.5.1** still runs the old uninstaller. Choose "Do not uninstall" in the installer.

**Code:** `desktop/src-tauri/installer.nsh`, `.github/workflows/desktop.yml`

## 21. Open chats stop working after an update, and the message is not clear enough

**Problem:** An update must close ToolDock, so AI apps that are already open lose their connection.
Codex then says "Transport closed". Users do not know what this means or what to do.
ToolDock cannot connect again by itself, because the AI app starts it. Restarting only ToolDock does not help.

v0.5.1 says "Start a new chat in your AI apps". This was not clear enough. In our test, the user kept the old chat, and it still did not work.

**Fix:** Show clear steps for each connected AI app. Say that the user can keep the chat.

> **ToolDock was updated. Restart your AI apps to use it again.**
>
> - **Codex or Claude Code in VS Code:** Press Ctrl+Shift+P, type "Reload Window" and press Enter. Then open your chat again.
> - **Claude Code or Gemini CLI in a terminal:** Close it and start it again.
> - **Claude Desktop:** Quit it and open it again.
>
> If your AI says "Transport closed", it means the same thing: restart the AI app.

- Show this message in the installer too, before it closes ToolDock.
- Warn that a restart stops work that the AI is still doing.
- Keep the message on Home until each app has opened ToolDock again. Then show "Codex is connected again".
- Show the same steps under "Help" on the AI apps screen, so users can find them later.

**Before building:** Check that these steps really work in each app. "Reload Window" works with Codex, and the user could keep the chat.

**Code:** `desktop/src/App.tsx`, `desktop/src/screens/Apps.tsx`, `desktop/src-tauri/installer.nsh`

## 22. The main card on Home is hard to understand

**Problem:** The card says "49% less for your AI to read", "Sent to AI" and "Not sent". Many users do not know what a token is,
and "Not sent" sounds like something went wrong.

**Fix:** Show a simple before and after:

> **ToolDock saved you 20,011 tokens**
>
> Without ToolDock: 40,759 (long bar)
>
> With ToolDock: 20,748 (short bar)
>
> Your AI read about half as much. Tokens are small pieces of text that an AI reads. Fewer tokens cost less.

Use the same words on the Savings screen.

**Code:** `desktop/src/screens/Home.tsx`, `desktop/src/screens/Savings.tsx`

## 23. The Approvals page is not needed anymore

**Problem:** ToolDock now asks only once for each AI app and folder. The page is empty almost all the time.

**Fix:** Remove it from the menu. Show the question on top of every screen when an AI app asks, with "Allow" and "Don't allow".
Keep the Windows notification. Folders already shows every permission, and the user can change it there.

**Code:** `desktop/src/App.tsx`, `desktop/src/screens/Approvals.tsx`, `desktop/src/screens/Home.tsx`

## 24. Websites are too hard to set up for people who are not technical

**Problem:** The user must choose a "tunnel", copy a command and run it in a terminal.

**Fix:** Do not use the word "tunnel". Offer two choices, and let ToolDock install what is needed after one click:

- **Try it now:** ToolDock downloads Cloudflare's free program and checks that it is the real one. No account is needed.
  The address changes after each restart, so the user must add it to the website again. Cloudflare could technically read what is sent.
- **Use it every day:** ToolDock installs Tailscale and shows each step. It needs a free account, but the address stays the same.
  Tailscale cannot read the documents.

Before that, say: "Using Claude? The Claude Desktop app works without this setup."

ToolDock cannot add itself to the website. The user must still paste the address there and type the code. Show pictures for that.

**Check first:** We have not tested Tailscale or the real websites yet. Test both by hand before building the easy version.

**Code:** `desktop/src/screens/Websites.tsx`, `src/tooldock/browser/tunnels.py`

## 25. Tests started through PowerShell have no short result

**Problem:** Codex must set the place of the test browser, so it starts Playwright through PowerShell.
ToolDock then does not see that it is a test. The AI got 1,067 tokens instead of about 60.

**Fix:** Let the AI give settings such as `CHROMIUM_PATH` together with the command. Then it does not need PowerShell.

**Code:** `src/tooldock/terminal_tools.py`, `src/tooldock/terminal/runner.py`

## 26. Updating takes too many steps

**Problem:** The user must find the installer, run it and choose "Do not uninstall" each time. This is annoying.

**Fix:** Add an "Update now" button in ToolDock. It downloads the new version, checks it and installs it without questions.
Say what is new, and let the user choose "Later".

**Needs first:** a public place for the downloads (GitHub Releases), and a key that proves an update is really from us.
The key is free. It is not the same as the certificate that stops the Windows warning.

**Code:** `desktop/src-tauri`, `.github/workflows/desktop.yml`

## 27. Users must restart their AI apps after every update

**Problem:** The AI app starts ToolDock and keeps talking to that copy. An update has to close it, so the chat loses ToolDock.

**Fix:** Put a very small helper program between the AI app and ToolDock. The AI app starts only the helper.
During an update, the helper keeps running, waits, and then connects to the new ToolDock. The chat does not notice.

- The user must still restart the AI app if the helper itself changes. This should be rare.
- A command that is running during the update still stops. ToolDock should wait until it is finished, or ask first.
- Each AI app must be restarted one last time to change to the helper.

**Check first:** If an update adds new tools, find out if Codex and Claude Code show them in an open chat.

**Code:** new helper program, `src/tooldock/connect/app.py`, `desktop/src-tauri/installer.nsh`

## 28. The restart message names only some AI apps

**Problem:** After an update, the message said "Restart Codex to use it again". Other connected AI apps were not named.
ToolDock names only apps that have already used it. Users then think that the message is only for Codex.

**Fix:** Write the message for all AI apps:

> **ToolDock was updated. Restart your AI apps to use it again.**
>
> - **In VS Code (Codex, Claude Code and others):** Press Ctrl+Shift+P, type "Reload Window" and press Enter. Then open your chat again.
> - **In a terminal:** Close the AI app and start it again.
> - **Claude Desktop:** Quit it completely, then open it again.

Below that, list every connected app and show which ones work again: "Codex: works again", "Claude Code: restart it".
If an app has never used ToolDock, say "Claude Code: not opened yet".

**Code:** `desktop/src/Restart.tsx`, `src/tooldock/desktop.py`

## 29. Commands with a short output cost more with ToolDock

**Problem:** ToolDock adds about 20 tokens to each answer (run ID, status and time). When the output is very short, this costs more than it saves:

| Command | Without ToolDock | With ToolDock | After the fix, about |
|---|---|---|---|
| `npm run typecheck` | 11 | 31 | 14 |
| `npm run build` | 177 | 186 | 48 |

The comparison is also not fair to ToolDock. Codex's own terminal can add about 26 tokens to each answer too, and we do not count that.

**Do not send these commands to the normal terminal.** The same command can print a long error next time, and then ToolDock saves a lot.
ToolDock also cannot know how long the output will be before the command runs.

**Fix:** Make the answer shorter when a command worked:

- If the whole output is in the answer, leave out the run ID and the time. The AI does not need them.
- Leave out the lines that npm adds, like "> typecheck".
- For scripts like `npm run build`, send only the last few lines. Say that there is more, so the AI can ask for it.
  Do not do this for other commands, such as `git log`, because there the output is what the AI wants.
- If a command fails, change nothing. Then the AI needs the details.
- In Activity, say "Short output, nothing to save" instead of showing two numbers.

**Code:** `src/tooldock/terminal_tools.py`, `desktop/src/screens/Activity.tsx`

## 30. ToolDock does not start in some Codex chats, and nobody tells the user

**Problem:** We asked Codex to run tests in an old chat, without saying "ToolDock". Codex used its own terminal.
It did not ignore ToolDock. It could not use it, because ToolDock did not start in this chat.
Codex starts ToolDock inside the folder of the chat. This chat was from an older folder that does not exist anymore.
Codex wrote "The directory name is invalid" in its own log, but the user saw nothing useful.

**A second risk:** Codex waits 10 seconds for ToolDock to start. In this test, on a busy computer, one start took about 10 seconds.
The AI can also send its first commands before ToolDock is ready.

**Fix:**

- Tell Codex to always start ToolDock in ToolDock's own folder, with the setting `cwd`. Then the folder of the chat does not matter.
- Give ToolDock more time to start, with the setting `startup_timeout_sec`.
- Add both to apps that are already connected. Do not ask the user to connect again.
- Check if the other AI apps have the same problem.
- Make ToolDock start faster.
- Under "Not working?", say: "If your AI does not use ToolDock, start a new chat."

**Issue 6 is still open.** In this chat, the AI never knew about ToolDock. So we still do not know if it chooses ToolDock by itself.

**Code:** `src/tooldock/connect/codex.py`, `desktop/src/Restart.tsx`

## 31 to 37. Found during the analysis for v1

The [analysis](analysis-v1.md) explains these problems. This is how v0.8 fixes them:

- **31:** A script like `npm run a && npm run b` now runs step by step, and each step gets exact numbers.
  Scripts with other shell signs, or with a step that is not a script, still show the end of the log.
- **32:** Tests may run for 60 minutes. If they are stopped, ToolDock shows the results so far and how many did not run.
  This works for pytest and Playwright. Vitest and Jest write their results only at the end.
- **33:** ToolDock now reads comments, page headers and footers, diagrams and hidden slides, rows and columns.
  It counts the pictures and charts it cannot read, and says so in every answer.
- **34:** Excel shows 25%, $1,234.50 and 2026-03-04. If Excel rounds a number on the screen, ToolDock still shows the cents.
- **35:** The app includes a file with the licenses of all 330 packages. Settings, "Show licenses" opens it.
- **36:** GitHub now installs the app on Mac and Linux, opens it and checks that it keeps running.
  The Mac app has a simple signature. Nobody has tested the apps by hand there yet.
- **37:** The AI can run only the tests that still fail, and can stop after some failures. Failures with the same message are shown once.
  In our own tests, checking one fix took 9 seconds instead of 178.
  With Playwright older than 1.62, a script that names test files runs those files completely.

**Tested with real files:** 64 public Word, Excel and PowerPoint files, made by many programs. 62 were read.
One was damaged, and one Excel file has settings that our Excel reader does not accept. Both give a clear message.

## 38 to 40. Found with real files before the first release

We tried 6 real PDFs, two of them in Bangla, and 19 Excel files from real work. v0.8.0 was never published because of this.

- **38:** With the number format `0."00"`, ToolDock showed 5 as 500. Now it shows the plain number when a format has digits next to it.
  Afterwards we compared 30,918 numbers from public and real files. All were right.
- **39:** These PDFs store some signs in front of their letter. A search for "সিকিউরিটি" found nothing, now it finds the word 12 times.
  Joined letters are still wrong, because the PDF does not say which letters they are. ToolDock warns about it.
- **40:** One slide file had text only inside pictures, and ToolDock named 2 of 45 pages. Now it names all pages with large pictures.

## 41. The money on Home looks too small

**Problem:** After the first days, with 27 commands and 3 document requests, Home showed about $0.49. That looks like nothing.
But the AI had 62% less to read, and that is what helps people with a monthly plan. On a day without work, it can even show a minus.

**Now:** "Your AI had 62% less to read" is the big number, and the money comes last. When nothing was done yet, Home says that and shows no minus.

**Code:** `desktop/src/screens/Home.tsx`

## 42 to 45. Found in the comparison with RTK and pdfctx

The [comparison](comparison.md) has all numbers, and the [plan for version 2](version-2-plan.md) says what we do about it.

- **42:** ToolDock kept the end of a long output. That is right for a build, but `git log` starts with the newest commit.
  **Now:** A long `git log` has one line for each commit, the newest first. A long `git diff` starts with a list of all changed files and the line where each one starts.
  **Code:** `src/tooldock/terminal/git.py`
- **43:** `git status` needed 93 tokens, and 111 with ToolDock, because of the names around the text.
  **Now:** When a command worked and its whole output is short, the AI gets exactly that output and nothing around it. `git status` also comes without the advice for beginners.
  **Code:** `to_text` in `src/tooldock/tools.py`
- **44:** ToolDock searched for every word, also "what" and "the". And other documents changed the order of the results.
  **Now:** It leaves out everyday words, and only the document itself decides the order. The numbers are in the [comparison](comparison.md).
  **Code:** `src/tooldock/documents/search.py`, `src/tooldock/storage/cache.py`
- **45:** The AI had to know the file first. "Which file talks about late payment?" needed one search for each file.
  **Now:** Without a file, the search looks in all documents of the folder, or of a subfolder. Words in the file name count too. Files that could not be searched are named.
  **Still open:** A folder with more than 500 documents must be searched one subfolder at a time.
  **Code:** `get_many` in `src/tooldock/documents/index.py`, `search_many` in `src/tooldock/documents/reader.py`

# Test by hand

Start a new chat in the AI app first. Old chats cannot see ToolDock.

- [ ] Ask "What documents can you see in ToolDock?" It shows only files from your folder.
- [ ] Ask about something in one of the files. The answer is right.
- [ ] Ask it to use ToolDock to read a file in another folder. ToolDock says no.
- [ ] Turn on commands for the folder. Ask it to run your tests with ToolDock. ToolDock asks you first, under Approvals.
- [ ] Open Activity. You can see the test run.
- [ ] Open Savings. You can see the tokens.
- [ ] Do the test in issue 6.
