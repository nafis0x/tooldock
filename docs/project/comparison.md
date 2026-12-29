# ToolDock compared with RTK and pdfctx

Tested on 2026-12-29 on one Windows 11 computer. ToolDock 0.8.1, [RTK](https://github.com/rtk-ai/rtk) 1.4.0 (open source edition), [pdfctx](https://github.com/StanislavV01/pdfctx) 0.4.1.

## In short

- **RTK is as good as ToolDock for tests, and better for git.** ToolDock is better for programs that RTK does not know.
- **pdfctx finds the right page more often** when the question is long and the document is a company report. It uses three times as many tokens.
- **ToolDock is alone with four things** in this test: Excel, repairing Bangla text, a warning for missing pictures, and running only the failed tests.

## The three tools

| | ToolDock | RTK | pdfctx |
|---|---|---|---|
| Stars on GitHub | 0 | 91,514 | 1,219 |
| First version | December 2026 | January 2026 | November 2026 |
| Commands and tests | Yes | Yes, more than 100 commands | No |
| Documents | PDF, Word, Excel, PowerPoint, CSV | No | PDF, Word, PowerPoint, HTML |
| How the AI uses it | The AI must choose it | **By itself**, in more than 10 AI tools with a hook or plugin | The AI must choose it |
| Tokens for each new chat | 1,288 | 0 with a hook | 1,218 |
| Window for people without a terminal | **Yes** | No | A demo in the browser |
| Asks for permission for each folder | **Yes** | No | You choose the folder when you start it |

Stars and features are from their pages. Everything below was measured.

## Commands and tests

Tokens that the AI reads. The best number is bold.

| Command | Plain | RTK | ToolDock |
|---|---|---|---|
| pytest, 2,000 tests, 3 fail | 1,030 | **127** | 137 |
| Playwright, 14 tests, 6 fail | 1,909 | 318 | **212** |
| Vitest | 425 | 420 | **159** |
| Own build program, 3,000 lines, 1 error | 50,748 | 50,748 | **518** |
| `git status` | 93 | **19** | 111 |
| `git log -20` | 928 | **434**, all commits | 501, **the newest commits are missing** |
| `git diff`, several commits | 7,906 | 6,779, almost everything | 515, **only the end** |

Both tools named every failed test. What we learn:

- **`git log` and `git diff` are wrong in ToolDock.** It keeps the end of a long output. That is right for a build, but here the start matters. The small number is not a saving, because the AI has to ask again.
- **`git status` costs more with ToolDock than without it.** RTK promises that it never does.
- RTK passes on programs that it does not know. Its command `rtk err` can shorten them, but the AI must choose it.

RTK does not run only the failed tests by itself. An AI can still use options such as `pytest --lf`.

## Documents

### Our own files

These are the files of our [benchmark](../../benchmarks/README.md). We wrote the questions, so this is our home ground.

| File | pdfctx found | Tokens | ToolDock found | Tokens |
|---|---|---|---|---|
| PDF, 492 pages, 8 searches with good words | 7 | 3,665 | **8** | **965** |
| The same 8 as normal questions | 3 | 3,734 | 3 | **1,402** |
| Word, 2 searches | 2 | 1,991 | 2 | **45** |
| PowerPoint, 2 searches | 2 | 149 | 2 | **101** |
| Excel, 2 searches | cannot read it | | **2** | **333** |

Tokens are the average for one search. Both tools need 26 seconds to prepare the 492-page PDF.

### Company reports

27 questions about 14 real reports from [FinanceBench](https://github.com/patronus-ai/financebench). This is the home ground of pdfctx: a part of these questions was used to improve it.
We took every sixth report in the alphabet, so nobody chose them by the result. Each question was sent as it is. A search counts when the page with the answer is in the reply.

| Tokens for one search, about | pdfctx | ToolDock |
|---|---|---|
| 1,400 | | **10 of 27** |
| 2,000 | 7 of 27 | |
| 3,000 | **12 of 27** | 11 of 27 |
| 4,200 | **18 of 27** | 12 of 27 |

**One experiment:** ToolDock searches for every word of a question, also "what", "is" and "the". Without such words, it finds **16 of 27** instead of 12, with the same tokens.

### Difficult files

| | pdfctx | ToolDock |
|---|---|---|
| Bangla PDF, search for "সিকিউরিটি" | 8 results, none with the word, no warning | Finds the word, and warns about wrong letters |
| Slides with text only in pictures | No warning | Names the pages it could not read |

## What changed after this test

The tables above show ToolDock 0.8.1. These repairs are done, but not released yet.

**git**, measured again on the same day. There were more commits by then, so the numbers differ from the table above.

| Command | Plain | RTK | ToolDock |
|---|---|---|---|
| `git log -20` | 1,142 | 564 | **507**, all 20 commits |
| `git diff`, 8 files | 4,810 | 4,216 | **536**, all 8 files are named, and the AI can read each one |
| `git status` | 184 | **79** | 126 |
| `git show --stat` | 114 | 114 | 114 |

ToolDock shows the first line of each commit message and the start of the changes. For more, the AI has to ask again.
A short output that is complete now reaches the AI without anything around it, so it does not cost more than without ToolDock.

**Search in company reports.** ToolDock leaves out everyday words, and other documents no longer change the order.
To be fair, we also tested 43 questions about 20 other reports that we had not used before.

| Test | Tokens for one search, about | Before | After |
|---|---|---|---|
| The 27 questions | 1,400 | 9 | **11** |
| | 4,300 | 13 | **18**, the same as pdfctx |
| 43 new questions | 1,400 | 16 | **21** |
| | 4,100 | 29 | **31** |

- "Before" differs by one from the first table, because more documents were in the index. That was the second mistake.
- Not every question got better. Of the 43 new ones, 2 were found before and are missed now.
- We did not test pdfctx with the 43 new questions.

**Search in all documents at once.** The same questions, but nobody says which file to look in. About 1,400 tokens and half a second for each search.

| | 14 reports, 27 questions | 20 reports, 43 questions |
|---|---|---|
| The right file is in the answer | 26 | 38 |
| The right file comes first | 17 | 16 |
| The right page is in the answer | 5 | 8 |

So this search is good for finding the **file**. For the page, the AI should then search that file alone, and the answer tells it to do that.
ToolDock does not accept questions with more than 500 letters. They count as not found here. We did not compare this with pdfctx.

## What this test does not show

- No AI took part. We counted tokens and looked for the answer in the reply. An AI often asks again with better words.
- The numbers are small: 27 questions are not enough for a final answer.
- We used the normal settings. pdfctx can add a better ranking and text recognition with more programs. RTK can do more with its pipelines.
- Tokens are estimates, counted in the same way for all three.
- The test programs are not in this repository yet. Before we post about this comparison, everybody must be able to repeat it, and both projects should have a chance to correct us.
