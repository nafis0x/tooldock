# ToolDock

**Your AI reads the answer, not the whole file.**

ToolDock is a free app that sits between your AI and your computer. Your AI can search big documents and run your tests, but it reads only the part that matters. That saves tokens, and your chats last longer.

It works with Codex, Claude Code and other AI apps, on Windows, Mac and Linux.

**[Download](https://github.com/nafis0x/tooldock/releases)** · [Install guide](docs/install.md) · [Report a problem](https://github.com/nafis0x/tooldock/issues/new/choose)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/home-dark.png">
  <img src="docs/images/home-light.png" alt="The Home screen shows that the AI had 73% less to read, and how many tokens and how much money that saved" width="800">
</picture>

*This picture and the one of Activity show example data.*

## The result

Tokens are the small pieces of text that an AI reads and that you pay for.

| Job | Without ToolDock | With ToolDock | Saved | Correct? |
|---|---|---|---|---|
| PDF with 492 pages, 8 questions | 410,573 | 7,721 | **98%** | 8 of 8 answers found |
| Excel with 4,000 rows, 2 questions | 58,094 | 667 | **99%** | 2 of 2 |
| Failed build, 3,000 lines | 49,958 | 518 | **99%** | Error found |
| 2,000 tests, every line | 42,534 | 137 | **99%** | Exact |
| 2,000 tests, usual output | 1,004 | 137 | **86%** | Exact |

"Without ToolDock" means that the AI reads the whole file or output. You can [repeat this test](benchmarks/README.md) in about one minute.

These are the 8 questions about the PDF, with the real numbers from the test:

<img src="docs/images/real-test.png" alt="All 8 questions with their tokens. Every answer was found. Together they needed 7,721 tokens, and reading the whole PDF once needs 410,573" width="520">

**It helps with big things, not with small ones.** We looked at 24 commands from real work. The 4 with more than 1,000 tokens of output got 80% smaller. The 20 shorter ones got only 4% smaller.

## Start in 3 steps

1. **[Download](https://github.com/nafis0x/tooldock/releases)** the file for your system and start it. Your system shows a warning, because the app is not signed yet. The [install guide](docs/install.md) explains what to do.
2. **Choose** your AI app and one folder.
3. **Start a new chat** in your AI app and ask: "What documents can you see in ToolDock?"

## What you can ask

- "What does the contract say about late payment?" You get the text and the page number, so you can check it.
- "What is the total of order 3127?" Your AI finds one row in a big table.
- "Run all tests in this project." Your AI gets the exact numbers and the errors, not thousands of lines.
- "Fix it, then run only the tests that failed." Checking a fix takes seconds, not minutes.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/activity-dark.png">
  <img src="docs/images/activity-light.png" alt="The Activity screen shows a test run with its failures, time and saved tokens" width="800">
</picture>

## What it can do

| | |
|---|---|
| **Read** | PDF, Word, Excel, PowerPoint, CSV, text and Markdown. It says what it could not read, such as pictures and scanned pages |
| **Run** | Any command. It counts pytest, Vitest, Jest and Playwright tests exactly |
| **Show** | Every command, how long it took, and how many tokens and how much money you saved |

## You stay in control

- **Your files stay on your computer.** Only the parts that your AI asks for are sent to that AI.
- **You choose the folders.** ToolDock opens nothing else, blocks common secret files and never changes your documents.
- **It asks before an AI app may run commands.** One yes counts for that app and folder, and you can turn it off at any time.

A command can do everything that you can do on your computer, also outside the folder. Allow commands only for apps and projects you trust.

## AI apps

| AI app | How well is it tested? |
|---|---|
| Codex | Used on real projects |
| Claude Code | The connection works. Real use is still being tested |
| Gemini CLI, VS Code chat, Claude Desktop | ToolDock writes their settings. Not tried in the real apps yet |
| Claude, ChatGPT and Gemini in the browser | [Experimental](docs/websites.md) |

## This is a beta

- **Windows** is tested by hand and automatically. **Mac and Linux** are tested only automatically. Please tell us if it works for you.
- ToolDock does not help much with short outputs. Under about 1,000 tokens, there is little to save.
- Each new chat costs about 1,300 tokens, because your AI reads what ToolDock can do.

See everything it [can and cannot read](docs/limits.md), and the [known issues](docs/project/issues.md).

## Learn more

| Guide | |
|---|---|
| [Install and update](docs/install.md) | Windows, Mac, Linux, or from the source code |
| [Commands and tests](docs/commands-and-tests.md) | Permission, long tests, and running only what failed |
| [AI in the browser](docs/websites.md) | Use ToolDock with Claude, ChatGPT or Gemini websites |
| [ToolDock in a terminal](docs/terminal.md) | Every command, without the app |
| [Limits](docs/limits.md) | What it can and cannot read |

## Help

- **Something is wrong?** [Tell us here](https://github.com/nafis0x/tooldock/issues/new/choose). Wrong answers matter most.
- **Found a security problem?** Please [report it privately](SECURITY.md).
- **Want to change the code?** Start with [CONTRIBUTING](CONTRIBUTING.md).

ToolDock is open source under the [Apache 2.0 license](LICENSE).
