# Analysis: where ToolDock should focus before v1

Written on 2026-12-27 for v0.7. It answers three questions:

1. Should ToolDock focus on work with a lot of output?
2. Is it ready to read PDF, Word, PowerPoint and Excel files?
3. Should we build our own Playwright, for example in Rust?

## Short answer

| Question | Answer |
|---|---|
| Focus on work with a lot of output? | **Yes.** Almost all savings come from it |
| Ready for documents? | **Mostly.** The main text is read well. Some parts are missing, and sometimes ToolDock does not say so. Fix that before v1 |
| Build our own Playwright? | **No.** It would be a huge project and save about 3% of the time. Use the real Playwright and add smart features around it |

## 1. Where the savings come from

These are 24 real commands that Codex ran with ToolDock on two projects on one day:

| Full output | Commands | Without ToolDock | With ToolDock | Saved |
|---|---|---|---|---|
| Under 200 tokens | 11 | 1,185 | 1,203 | -2% |
| 200 to 500 | 7 | 2,438 | 2,165 | 11% |
| 500 to 1,000 | 2 | 1,074 | 1,133 | -5% |
| **Over 1,000** | **4** | **21,455** | **4,204** | **80%** |
| Two document searches | 2 | 10,723 | 273 | **97%** |

- **4 of the 24 commands made 99% of the command savings.**
- Short commands neither help nor hurt. A short search costs about 12 to 22 tokens more. That is nothing compared with one long test run.
- Every new chat costs about 1,250 tokens, because the AI reads what ToolDock can do. ToolDock must first save that much.

The numbers compare ToolDock with an AI that reads everything in full. A careful AI reads less, so the real saving is smaller.
We still need to do the same task with and without ToolDock before we publish a percentage.

### What this means

- **Do not hide short commands from ToolDock.** Nobody knows before a command runs if its output is short. The same command can fail with a long error.
- **Put new work into long output.** This list shows where to look:

| Work | How much output | State today |
|---|---|---|
| Reading long documents | Very high | Works. 97% saved in our test |
| Browser tests with many failures | Very high | Works for simple commands. See problems A and B |
| Listing all tests of a project | High. 4,994 tokens in our test | Works. Only 608 were sent |
| Failed builds | High | Works, but the same error can appear many times |
| Looking at web pages in a browser | Very high | Not built. See part 3 |
| Large search results, server logs, JSON answers | High | Only the end is shown. Could be smarter |
| Large tables (CSV and Excel) | Very high | The AI must read rows. It cannot ask for a total or a filter yet |

**Best next steps for saving tokens:**

1. **Group equal failures.** 33 failed tests often have one cause. Show the cause once, with the number of tests.
2. **Ask questions about tables.** "What is the total for March?" should send one number, not 5,000 rows.
3. **Shorten large search results.** Group them by file and show the count.

### Two problems we found in these runs

**A. Scripts with several steps have no short test result.** The script was `npm run test:e2e && npm run test:e2e:public`.
ToolDock understands one test program for each command, so it showed the end of the log instead of "12 failed, 160 passed".

**B. Long tests are stopped after 10 minutes.** The browser tests were stopped by ToolDock's time limit, and Codex had to start them again.
Ten minutes of work were lost. The limit should be longer for tests, and ToolDock should show the results up to that moment.

## 2. Are documents ready for v1?

I made one file of each type and put a different test word into every part. Then I checked which words ToolDock found.

| Part | Word | PowerPoint | Excel | PDF |
|---|---|---|---|---|
| Normal text and headings | Yes | Yes | Yes | Yes |
| Tables | Yes, also tables in tables | Yes | Yes | Yes |
| Footnotes, speaker notes | Yes | Yes | - | As page text |
| Text boxes and groups | Yes | Yes | No test | - |
| Charts | No test | Yes, with the numbers | **No** | No |
| Hidden slides, sheets and rows | - | Yes, but not marked as hidden | Yes. Only sheets are marked as hidden | - |
| Comments | **No** | No test | **No** | **No** |
| Page header and footer | **No** | - | No test | As page text |
| Text inside pictures | **No** | **No** | No | No, but the page is marked as unreadable |
| Percent and money | - | - | **0.25 instead of 25%** | - |

It also works as planned with a locked PDF (clear message), formulas without a saved result (warning) and tables over 5,000 rows (warning).

### What is wrong

- **ToolDock is silent when parts are missing.** For PDF it says "this page cannot be read". For Word and PowerPoint it says nothing about pictures and comments.
  The AI then thinks it has read everything. **This is the most important problem,** because a wrong answer costs more trust than a missing feature.
- **Excel numbers lose their meaning.** 25% becomes 0.25, and a date gets a useless time ("2026-03-04 00:00:00").
- **Old files do not open:** `.doc`, `.xls` and `.ppt`. Neither do `.rtf`, `.odt`, `.html` and `.epub`.
- **Scanned PDFs cannot be read,** because there is no text recognition (OCR).

### What I would do

| Step | Before v1? | Size |
|---|---|---|
| Say what is missing, such as "3 pictures and 2 comments were not read" | **Yes** | Small |
| Show percent, money and dates in Excel like Excel does | **Yes** | Small |
| Read Word comments, headers and footers, and Excel comments | **Yes** | Small |
| Mark hidden slides and rows | **Yes** | Small |
| Test with 20 to 30 real files from different programs (Word, Google Docs, LibreOffice) | **Yes** | Medium |
| Questions about tables: filter, total, group | Good for v1 | Medium |
| Read scanned pages (OCR) | After v1 | Large. Makes the app bigger and slower |
| Old Office files | After v1 | Medium. Until then, say "save it as .docx" |

**When is it ready for v1?** When every part of the table above is either read, or ToolDock says that it was not read.

## 3. Should we build our own Playwright?

[Playwright](https://github.com/microsoft/playwright) is a free tool from Microsoft that controls a real browser and tests websites. It works with Chromium, Firefox and WebKit.

### Would Rust make it faster?

**Only a little, because Playwright is not the slow part.** These are real browser tests from one of our projects:

| Run | Total time | Time inside the tests | Everything else |
|---|---|---|---|
| 20 tests, first run | 551 s | 538 s | 13 s (2%) |
| 20 tests, second run | 394 s | 380 s | 14 s (3%) |

"Everything else" is starting Playwright, the browser and the web server. Even if Rust made this part **zero**, a 6.5 minute run would still take about 6.3 minutes.
Inside the tests, the time goes to the browser, the page, animations and waiting. Rust changes none of that.

Playwright also does small work inside each test, for example for each click. I tried to measure it, but other tests were running and the numbers were not reliable.
Projects that rebuilt it in Rust report more speed. [Rustwright](https://github.com/Skyvern-AI/rustwright) says 2.55 times faster than Playwright for Python.
But that is their own test with 17 small cases, and they say themselves that it is not final. Small cases also do not wait for real pages.

### What really makes browser tests faster

In the second run, **one test took 306 of the 380 seconds.** So these help much more than another language:

| Idea | Possible effect on this run |
|---|---|
| Split the longest test and run parts at the same time | From 6.5 minutes to about 2 (estimate for 4 processor cores) |
| Run only the tests that failed last time | Often seconds instead of minutes |
| Stop after several failures with the same cause | Saves up to 30 seconds for each failed test that only waits |
| Skip the slow test during daily work | From 6.5 minutes to about 1.5 |

### What would it cost to build our own?

- **It is huge.** Playwright controls three browsers, brings its own browser versions, and has a test runner, recorder, report and debugger. A whole team at Microsoft works on it.
- **It never ends.** Browsers change every few weeks.
- **People would have to rewrite their tests** or trust that ours behaves exactly the same.
- **The app would grow.** ToolDock is 51 MB now. A browser alone is much bigger.
- **It hides our strength.** People can already get Playwright for free. Short, exact answers for their AI are what ToolDock adds.

The license is not the problem. Playwright uses Apache 2.0, like ToolDock, so we may use and change it if we keep the notices.

### What we should build instead

Use the Playwright that is already in the user's project, and add what is missing for an AI:

| Feature | Why it helps | Size |
|---|---|---|
| 1. Understand scripts with several steps (problem A) | Exact results for real projects | Small |
| 2. No lost results on a time limit (problem B) | No repeated work | Small |
| 3. Group failures with the same cause | 33 failures become 2 or 3 causes | Medium |
| 4. "Run only what failed" | Much faster repair. Playwright already has `--last-failed` | Small |
| 5. Stop early when everything fails for one reason | Saves minutes | Medium |
| 6. Check first if the test browser is installed | Avoids a run where all tests fail | Small |
| 7. Say which tests are slow and could run at the same time | Shows the user where the time goes | Small |
| 8. Describe the picture of a failed test in words | The AI understands a visual problem | Large. Not now |

### The best option: a fast repair loop

One more real run shows where the time goes. Codex ran all browser tests of a project:

| | Tests | Time |
|---|---|---|
| Passed | 141 | 536 s |
| Failed | 33 | 312 s. Many of them only waited 30 seconds and then gave up |
| Start, build and pauses | | 152 s |
| **Total** | **174** | **1,000 s (16.7 minutes)** |

**17 of the 33 failures had the same cause:** the test found two fields with the same label. The full output was 32,344 tokens.

An AI must do this many times: run, read, fix, run again. So the biggest win is not a faster browser. It is **not running everything again after each fix**:

| Step | Today | With the repair loop (estimate) |
|---|---|---|
| Read the failures | 2,062 tokens, with many equal errors | A few hundred tokens: "17 tests: two fields have the same label" |
| Test again after a fix | 16.7 minutes for all tests | **About 2 to 3 minutes** for the 33 failed tests |
| The first run, if something is very wrong | Up to 16.7 minutes | Stops after 10 failures, if the AI asks for it |

The estimate uses the average time of the passed tests in this run, about 4 seconds each.

**How it works for the AI:**

1. Run all tests. ToolDock groups the failures by cause.
2. Fix one cause.
3. Say "run only what failed". ToolDock remembers the failed tests, so the AI does not have to list them.
4. When they pass, run all tests once at the end.

**Why this option:** it saves the most time in real runs, it is small, because ToolDock already knows which tests failed, and it also works for pytest, Vitest and Jest.
It uses the Playwright that is already in the project. Nobody has to change a test.

### A bigger chance: looking at web pages

AI agents also use Playwright to **look at** websites, not only to test them. That needs a lot of tokens, because each step can send the whole page.
One [comparison](https://www.webfuse.com/blog/playwright-mcp-vs-playwright-cli) reports about 114,000 tokens for one task with Playwright MCP and 27,000 with Playwright CLI.
[Checkly](https://www.checklyhq.com/blog/mcp-vs-cli-token-efficiency/) tried it three times and found almost no difference. So nobody knows the real number yet.

This fits ToolDock well: show the AI only the part of the page it needs. But Microsoft already offers [Playwright CLI](https://playwright.dev/agent-cli/introduction) for this, and it is free.

**Do a small test first:** let Codex do the same task three times with Playwright MCP, with Playwright CLI, and with Playwright CLI through ToolDock.
Build something only if ToolDock saves at least 40% more than Playwright CLI alone.

## Recommended order

1. **v0.8, the beta:** documents you can trust, problems A and B, and the fast repair loop. See the [beta plan](beta-release-plan.md).
2. **v0.9:** what the first users report, and tests with many real files.
3. **More speed for browser tests:** check the browser first, and say which tests are slow or could run at the same time.
4. **Measure:** the same tasks with and without ToolDock. Then we can publish an honest number.
5. **v1:** when steps 1 to 4 are done, and nobody lost trust in an answer during the beta.
6. **After v1:** questions about tables if they are not in v1, OCR, web pages, old Office files.

## How sure are these numbers?

- The token numbers come from ToolDock's own records of one day, two projects and one AI app (Codex). They are estimates of tokens.
- The document test used one made-up file for each type. Real files can behave differently.
- The browser times come from the logs of three complete runs of two projects.
- Sizes (small, medium, large) are my judgment, not measurements.
- The numbers about Playwright MCP, Playwright CLI and Rustwright come from their authors or from blogs. I did not repeat them.
