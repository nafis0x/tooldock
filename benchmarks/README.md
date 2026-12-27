# Benchmark

`measure.py` shows how much an AI has to read with and without ToolDock. It takes about one minute and uses no AI:

~~~powershell
uv run python benchmarks/measure.py
~~~

- It downloads one public document from NIST (6 MB, 492 pages) and keeps it in your temporary folder. It makes all other files itself.
- It sends the same requests as an AI app, and uses its own temporary settings.
- It checks that every answer is really in the reply, and that the test results are exact.
- Tokens are estimates. "Without ToolDock" means that the AI reads the whole file or output.

What it does not show: how an AI chooses its searches, and if it understands the answer. For that, compare the same task with a real AI, with and without ToolDock:

- Use synthetic or public files only, the same questions, and the same version of the AI app.
- Write down if the answer was correct, all tokens including repeated tries, and the time. Write "unknown" for anything you cannot measure.

See section 6 of the [requirements](../docs/project-requirements.md) and the [validation plan](../docs/superpowers/plans/2026-12-19-validation.md).
