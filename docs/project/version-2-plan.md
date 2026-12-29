# Plan for version 2

Written on 2026-12-29, after the first public release (v0.8.1) and the [comparison](comparison.md) with RTK and pdfctx.

## The goal

> When somebody asks "Why not RTK or pdfctx?", there is a short and true answer.

RTK has more than 90,000 stars, so many people want this. But we cannot win by doing the same with less experience. This is our place:

**ToolDock is for people who work with big Office and PDF files, and for developers who repair tests with an AI. One app, no terminal needed.**

## Rule 1: feedback comes first

This plan is our best guess. Real users know better. When feedback arrives, it goes into the table at the end, and this order counts:

1. A wrong answer or a wrong number. Fix it at once and release it.
2. Somebody cannot install or start ToolDock.
3. The same wish from three people.
4. This plan.

## What we take from the others

We learn from their ideas and write our own code.

| From | What they do well | What we do |
|---|---|---|
| RTK | An output never costs more than without RTK | The same promise (step 1) |
| RTK | Short git answers without losing a commit | Keep the start for `git log`, a summary for `git diff` (step 1) |
| RTK | Works by itself. The AI does not have to think of it | Try a hook for Claude Code and Codex (step 4) |
| RTK | `winget install rtk-ai.rtk` | ToolDock in winget (step 5) |
| pdfctx | Finds the right page more often | Better search (step 2) |
| pdfctx | Searches all files at once | "Which file says something about ...?" (step 2) |
| pdfctx | Reads a whole document in parts for "list every ..." | Only if users ask for it |
| pdfctx | Reads scans with Tesseract | Text recognition as an extra (step 5) |
| pdfctx | Tests with real AI answers and says how sure the numbers are | A test with a real AI (step 3) |

## What we already do better, and must keep

Each of these needs a test, so that it never gets lost:

- Excel files, with the values as people see them
- A clear message for everything that could not be read
- Bangla and Hindi PDFs
- Short answers for programs that nobody knows, such as your own build script
- Running only the tests that still fail
- A window, permission for each folder and updates with one click

## The steps

### Step 1. Repair what the comparison found (v0.9)

| What | Done when | Size |
|---|---|---|
| ✅ `git log` shows the newest commits first (issue 42) | All 20 commits are there | Small |
| ✅ `git diff` starts with a list of all changed files (issue 42) | The AI sees every file, and can ask for one | Medium |
| ✅ A short output never costs more than without ToolDock (issue 43) | `git status` needs fewer tokens than without ToolDock | Small |
| ✅ Home shows "62% less to read" and not $0.49 (issue 41) | The percent is the big number | Small |

### Step 2. Better search (v0.9)

This is the most important step, because a missed page is a wrong answer.

| What | Done when | Size |
|---|---|---|
| ✅ Leave out words such as "what" and "the" (issue 44). Result: 18 of 27 | At least 16 of 27 in the report test, and no other test gets worse | Small |
| Search in the rows of a table together with their heading | A question about one number finds its row | Medium |
| More results when they are weak, fewer when they are clear | Better than pdfctx at 3,000 tokens | Medium |
| ✅ Search all documents of a folder at once (issue 45) | "Which file talks about late payment?" gives file and page | Medium |

**Be careful:** we must not tune ToolDock only for these 27 questions. We improve it with one part of the reports and check it with another part that we never looked at.

### Step 3. Prove it with a real AI (v0.9)

- 20 tasks, each done twice by the same AI: with and without ToolDock. Then the same with RTK and pdfctx.
- Write down: right or wrong, all tokens, the time.
- Put the test programs into `benchmarks`, so everybody can repeat them. Show the result to both projects first, then publish it, also where we lose.

This replaces our weakest claim. Today we can only say how much an AI has to read, not if its answers get better.

### Step 4. Works by itself (v1.0)

Today the AI has to choose ToolDock, and ToolDock costs 1,288 tokens in each new chat.

- Try a hook that sends long commands to ToolDock, first in Claude Code, then in Codex.
- It is a switch in the app, and it is off at the start, because it changes how the AI app works.
- Make the tool list shorter.

**Done when:** in 10 new chats, the AI uses ToolDock for tests and long documents every time, and nobody had to say it.

### Step 5. Easier to get and to trust (v1.0)

| What | Why |
|---|---|
| A signed Windows app | The red warning is the first thing that a new user sees |
| ToolDock in winget | One command, and people know the place |
| Text recognition for scans | The most common thing that ToolDock cannot read |
| Somebody from outside checks the security | ToolDock can run commands |

## What we do not build

- Filters for more than 100 commands. RTK does that well, and people can use both.
- A program between the AI app and its provider, or a control center for companies.
- Our own test browser.
- New kinds of files, unless three people ask for them.

## How we know that it works

| Question | Now | Goal for v1.0 |
|---|---|---|
| Right page in the report test, 4,200 tokens | 18 of 27 (v0.8.1: 12) | 18 of 27 |
| Right page in the second report test, 4,100 tokens | 31 of 43 (v0.8.1: 29) | 35 of 43 |
| Commands that cost more than without ToolDock | None in our test (v0.8.1: `git status`) | None |
| People who still use it after two weeks | 1 | 5 |
| Wrong answers that we cannot explain | | 0 |

**Stop and think again** if nobody uses ToolDock after four weeks. Then new features do not help, and we should ask people why.

## Decisions for you

| Question | My advice |
|---|---|
| Start with step 1 and 2 now, or wait for feedback? | **Start with both.** They repair real mistakes, and everybody needs them |
| Post about the comparison, for example on LinkedIn? | **Not yet.** First repair `git log`, then test with a real AI |
| Build the hook? | **Yes, but later.** It is the biggest advantage of RTK, and it needs care |

## Feedback

Add one line for each message. Do not write names or private details here.

| Date | Where | What they said | Kind (wrong answer, install, wish) | How many | What we did |
|---|---|---|---|---|---|
| | | | | | |
