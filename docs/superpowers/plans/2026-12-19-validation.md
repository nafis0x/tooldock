# ToolDock validation implementation plan

Revised 25 December 2026 to follow the first release order.

> **For agentic workers:** Use superpowers:executing-plans or superpowers:subagent-driven-development task by task.

**Goal:** Measure whether ToolDock saves tokens without reducing answer quality.

**Architecture:** Use deterministic synthetic inputs with known answers. Capture baseline and ToolDock runs per client.
**Tech Stack:** Python 3.12, pytest and MCP.
**Spec:** [Contracts](../specs/local-tools.md) and [requirements §6](../../project-requirements.md)

Run this plan in the test stage, after a version is built.

## Baselines
Compare with what a capable agent already does, not only with reading a whole file.
- Documents: the client's native PDF reading, an agent-written extraction script, and full Markdown from an existing converter such as MarkItDown or Docling.
- Tests: the agent's normal terminal run, and a run using quiet flags or tail.

Count ToolDock's tool definitions, follow-up calls and retries in its total.

## Review focus
- Duplicate headings need page evidence.
- Stale revisions invalidate results.
- Partial test runs cannot prove success.
- Missing token counts stay unknown.

## 1. Trial records
- [ ] Write tests/test_trials.py for an interrupted run, missing token counts and rejected mismatched client versions. Run uv run pytest tests/test_trials.py and confirm failure.
- [ ] Implement benchmarks/trials.py to compare only matched client, model, prompt and fixture revisions. Mark incomplete runs and missing usage explicitly.

## 2. Document trials
- [ ] Add a long synthetic PDF with repeated headings, similar tables on different pages and a revised copy.
- [ ] Assert the exact cited page, and invalidation after replacing the source.
- [ ] Record each baseline and ToolDock with cold and warm caches.

## 3. Test runner trials
- [ ] Add a passing suite, a 2,000-test suite with three known failures and an interrupted run.
- [ ] Record diagnosis accuracy and total tokens through to the fix, including log reads.

## 4. Decision
- [ ] Review output against benchmarks/README.md. Publish failures alongside successes.
- [ ] If a baseline performs equally well, revisit that feature before expanding it.

## Later
Spreadsheet trials over 150,000 synthetic rows, with mixed currencies and missing formula caches, accompany the Excel tools.
