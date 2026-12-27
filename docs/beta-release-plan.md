# Plan for the first beta

Written on 2026-12-27. Version 0.7 is merged into `main` and passed all checks. The beta should be **version 0.8**, after the fixes below.

## Goal of the beta

> 20 people who do not know us use ToolDock on a big file or a long test run, and get a correct answer.

The beta is not for making money yet. It should answer three questions:

1. Do people understand it without help?
2. Are the answers right?
3. Do they still use it after one week?

**Status on 2026-12-27:** All 8 fixes are built in v0.8. Point 8 is checked when GitHub has run it.

## The message

**"Your AI reads the answer, not the whole file."** The strongest proof is one picture: a 492-page PDF, 410,573 tokens without ToolDock, 7,553 with it.
The [release note](release-notes.md) is built around that. Everybody can repeat the test with one command.

## Must be fixed before the beta

The message is about big documents and long tests. So these two must not disappoint anyone.

| # | What | Why it cannot wait | Done when | Size |
|---|---|---|---|---|
| 1 | Say which parts of a document are missing (issue 33) | A wrong answer costs more trust than anything else | Word and PowerPoint say "3 pictures and 2 comments were not read" | Small |
| 2 | Read Word comments, headers and footers, and Excel comments (issue 33) | People expect it | The test file shows every part, or a message | Small |
| 3 | Show percent, money and dates in Excel correctly (issue 34) | 0.25 instead of 25% looks broken | Same text as in Excel | Small |
| 4 | Do not stop long tests after 10 minutes (issue 32) | We lost 10 minutes of real work | Tests may run for 60 minutes, and a stopped run still shows its results | Small |
| 5 | Understand scripts with several steps (issue 31) | Real projects use them | `a && b` gives exact numbers for both | Medium |
| 6 | Include the license texts of the packages in the app | We must do this when we share the app | The app has a file with all licenses, and Settings shows it | Small |
| 7 | **Fast repair loop for tests** (issue 37): group equal failures, run only what failed, stop early | This makes work with Playwright faster. One real run took 16.7 minutes, and 17 of 33 failures had one cause | The AI can say "run only what failed", and gets each cause once | Medium |
| 8 | Mac and Linux: check that the app really opens (issue 36) | GitHub tests the engine and builds the app there, but the window was never opened | GitHub starts the app on both systems and sees that it keeps running. The Mac app has a simple signature, or a Mac says "damaged" | Medium |

## Playwright: what we build and why

We do not build our own Playwright. It would save about 3% of the time. The [analysis](analysis-focus-documents-playwright.md) has the numbers.

**We build the fast repair loop around the real Playwright.** It saves the most, because an AI runs the tests again after every fix:

| | Today | With the loop (estimate) |
|---|---|---|
| Test again after a fix | 16.7 minutes | About 2 to 3 minutes |
| Read 33 failures | 2,062 tokens | A few hundred tokens |

It also works for pytest, Vitest and Jest. After the beta: check if the test browser is installed, and say which tests are slow.

## Must be tested by hand before the beta

| Test | Who | Why |
|---|---|---|
| Ask Codex about one real, long PDF of yours, and check 5 answers with the page numbers | You | So far, Codex searched only text files |
| Use Claude Code with ToolDock on a project | You | It was never tried, but it is the first app in our README |
| Install the app on another Windows computer, or ask a friend | You | We only know it from this computer and from GitHub |
| Open the app on a Mac and on Linux, if you know somebody | You | Until then, the release says that nobody tested it by hand |
| Read 10 to 20 real files (Word, Excel, PowerPoint, PDF) from different programs | Me, with public files | My test files were made by a program |

## Good to have, but not needed

- A short video or animated picture of the PDF question. This helps most for sharing it.
- README: start with the result, a picture and the download button.
- A file that says how to report a security problem.
- A short text inside the app for updates. The full release note is too long there.
- Lines that tell the AI to use ToolDock (issue 6). New Codex chats already do it by themselves.

## Not in the beta

Reading scanned pages, old Office files, questions about tables such as "total for March", our own browser tools, and an installer without the Windows warning.

## Every open issue

Nothing from the [issues list](issues.md) is forgotten:

| Issue | Plan |
|---|---|
| 31, 32, 33, 34, 35, 36, 37 | Fixed before the beta, see above |
| 6: the AI may not use ToolDock | Works in new Codex chats. Test with Claude Code before the beta |
| 24: easy website setup | Test "Try it now" with the real Claude website. If it fails, the beta says "experimental" |
| 26: Update button | Tested on release day with v0.8.1 |
| 27: chats survive updates | GitHub tests it with every change. Codex tests it on release day |

## Release day

1. I build v0.8 and run all tests. You try it once.
2. You push the new branch, open a pull request, wait until all checks are green, and merge it.
3. You copy the update key to a safe place and add it to GitHub as the secret `TAURI_SIGNING_PRIVATE_KEY`.
4. You push the tag `v0.8.0`. GitHub builds a draft release.
5. You download the Windows installer from the draft and install it, like a new user would.
6. You click **Publish**. Do not mark it as a pre-release, or the Update button does not find it.
7. The same day, we release a tiny v0.8.1. This is the only way to test the Update button for real, before many people have the app.

## The first two weeks

- Tell a few people first, not everybody. Fix what they find. Then post it more widely.
- Ask each person one question: "Was the answer right?"
- Answer every problem on GitHub within a day. For a new project, this matters more than new features.

**Ready for the next step when:** 20 people used it, nobody got a wrong answer that we cannot explain, and the update worked for everybody.

## Decisions for you

| Question | My advice |
|---|---|
| Release v0.7 today, or v0.8 with the fixes? | **v0.8.** The fixes are small, and the first impression counts |
| Mac and Linux too? | **Yes, you decided this.** The release says clearly that nobody has tested them by hand |
| What do we build for Playwright? | **The fast repair loop.** It saves the most time and is small |
| Publish the numbers? | **Yes,** together with the test that everybody can run |
