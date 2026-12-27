# Commands and tests

Your AI can run commands with ToolDock and gets a short result. The full output stays on your computer, and your AI can ask for any part of it.

## Permission

The first time an AI app wants to run a command in a folder, ToolDock asks you. After you click **Allow**, this app can run commands in that folder without asking again.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="images/question-dark.png">
  <img src="images/question-light.png" alt="ToolDock asks if Codex can run commands in a folder" width="700">
</picture>

**Allow this only for apps and projects you trust.** The AI can then run any command, and a command can also change or delete files outside the folder. You can turn it off at any time on the **Folders** screen.

## Tests

ToolDock counts the tests of **pytest, Vitest, Jest and Playwright** exactly, also when you start them with npm. Your AI gets:

- how many tests passed, failed and were skipped
- the names and the errors of the failed tests. Failures with the same message are shown once
- what changed since the last run, and which tests are slow

A test run that did not finish is never called passed.

## Check a fix quickly

You can ask your AI:

> Fix the failures. After each fix, run only the tests that failed. At the end, run all tests once.

ToolDock remembers which tests still fail. In our own tests, checking one fix took 9 seconds instead of 178.

Your AI can also stop a run after some failures. That helps when one problem breaks many tests.

## Long tests

- Tests may run for 60 minutes and other commands for 10. Your AI can ask for more.
- If a test run is stopped, you see the results so far. This works for pytest and Playwright.
- A script like `npm run a && npm run b` gives exact numbers for each step, if every step is another script.

## Good to know

- **Activity** shows every command, how long it took and how many tokens it saved.
- Commands are not in a sandbox. They have the same access to your computer as you.
- ToolDock hides common passwords and keys in the output, but it cannot recognize every secret.
- Playwright before version 1.62: if a script names test files, "only failed" runs these whole files.
- An AI app that can already open files or run commands can still do that without ToolDock.
