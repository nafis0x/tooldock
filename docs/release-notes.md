**Your AI reads the answer, not the whole file.**

ToolDock is a free app that sits between your AI and your computer. Your AI asks for something in a big file or runs your tests.
ToolDock does the work on your computer and sends back only the part that matters.

## The result

We asked questions about big files and ran long test runs. Tokens are the small pieces of text that an AI reads and that you pay for.

| Job | Without ToolDock | With ToolDock | Saved | Correct? |
|---|---|---|---|---|
| **PDF with 492 pages**, 8 questions | 410,573 | 7,721 | **98%** | 8 of 8 answers found |
| **Excel with 4,000 rows**, 2 questions | 58,094 | 667 | **99%** | 2 of 2 |
| **Word with 300 sections**, 2 questions | 55,223 | 90 | **99%** | 2 of 2 |
| **PowerPoint with 200 slides**, 2 questions | 19,834 | 202 | **99%** | 2 of 2 |
| **Failed build**, 3,000 lines | 49,958 | 518 | **99%** | Error found |
| **2,000 tests**, every line | 42,534 | 137 | **99%** | Exact |
| **2,000 tests**, usual output | 1,004 | 137 | **86%** | Exact |

In money: reading the 492-page PDF once costs about **$1.64** with Claude Opus 5.6 at API prices.
The 8 questions with ToolDock cost about **$0.04**.

**In real work with Codex,** on two projects in one day: 80% less for commands with a long output, and 97% less for searches in long documents.

**After a fix, your AI runs only the tests that failed.** With our own 165 tests, that took 9 seconds instead of 178.

## What you can use it for

- **Ask about long documents.** "What does the contract say about late payment?" You get the text and the page number, so you can check it.
- **Find one row in a big table.** "What is the total of order 3127?"
- **Run tests and builds.** Your AI gets "3 of 2,000 tests failed", the names and the errors, not thousands of lines. If 17 tests fail with the same message, it reads that once.
- **Keep long chats useful.** An AI that reads less has more room for your real work.

## Our goal

AI should work with everything on your computer without reading everything.
Your files stay on your computer. Only the parts that your AI asks for are sent to it. You choose the folders, and ToolDock asks before an AI app may run commands.

## Try it in 3 steps

1. Download the file for your system below, and start it. Your system shows a warning, because the app is not signed yet. The [install guide](https://github.com/nafis0x/tooldock/blob/main/docs/install.md) shows what to do.
2. Choose your AI app, such as Codex or Claude Code, and one folder.
3. Start a new chat and ask: **"What documents can you see in ToolDock?"**

The Home screen then shows how much ToolDock saved you.

## Check the numbers yourself

You do not have to believe us. This test takes about one minute, and no AI account is needed:

```
git clone https://github.com/nafis0x/tooldock
cd tooldock
uv run python benchmarks/measure.py
```

It downloads the same public PDF (NIST SP 800-53), makes the other files, asks the same questions and checks every answer.

## When it does not help

- **Short outputs.** In 24 real commands, outputs under 1,000 tokens got only 4% smaller. Longer ones got 80% smaller.
- **Very short chats.** Each new chat costs about 1,300 tokens, because your AI reads what ToolDock can do.
- **If your AI already reads only parts.** The numbers above compare ToolDock with reading everything. For the 2,000 tests, reading only the last 30 lines costs 290 tokens. ToolDock needs 137, but it also names every failed test for sure.

## This is a beta

- **Windows:** tested by hand and automatically. Windows shows a warning during the installation, because the app is not signed yet.
- **Mac and Linux: not tested by hand yet.** All automatic tests pass on both systems, but nobody has used the app there. Please tell us if it works for you.
- Some PDFs in Bangla, Hindi and similar languages store letters wrongly. ToolDock repairs a part of them and warns your AI, but a search can still miss words.
- Text inside pictures, scanned pages, and old files such as `.doc` and `.xls` cannot be read yet. ToolDock tells your AI when something is missing.
- Claude, ChatGPT and Gemini in the browser are experimental.
- Please report problems and wrong answers under [Issues](https://github.com/nafis0x/tooldock/issues). That helps the most.
