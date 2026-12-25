# ToolDock capability map
[Design](2026-12-19-foundation-design.md) · [Acceptance criteria by ID](../../project-requirements.md)

Each row owns its IDs. Dependencies indicate prerequisites, not release assignments. The first release takes F01 and F08, then F05 and F06, F35 and F40 with approved commands from F34, the desktop app and F27. See [release planning](../../project-requirements.md#7-release-planning-during-implementation).

| Owner | Requirements | Depends on | Proof |
|---|---|---|---|
| Workspace | F01 F09 F10 F11 F52 F53 | Local grants | Deny link escape, accept new files under one folder grant, reject stale writes and replay safely |
| Results | F21 F49 F50 F51 F54 F55 | Workspace | Revoke a source, reject its result and compare cold and warm output offline |
| Sheets | F02 F03 F04 F07 F12 F13 F14 F15 F16 | Workspace, results | Independent totals and preserved source on 150k rows |
| Documents | F05 F06 F17 F18 F19 F20 F56 | Workspace, results | Cite exact page, identify unreadable scans and retain units |
| Office output | F22 F23 F24 | Documents, sheets | Reopen templates and detect slide overflow |
| Adapters | F08 F25 F26 | Workspace | Same result and denials across clients |
| Desktop | F28 F29 F42 F43 F44 | Adapters | Per-client revocation and measured versus estimated usage |
| Browser bridge | F27 | Desktop | Expired pairing denied and offline worker reported |
| Automation | F30 F31 F32 F33 | Adapters, results | No duplicate updates after retries |
| Terminal | F34 F35 F36 F37 F38 F39 F40 F41 | Workspace, results | Redact logs, preserve exit status and cancel owned jobs |
| Macros | F45 F46 F47 | Sheets | No autorun and revision-bound consent |
| Database | F48 | Workspace, results | Reject writes and bound results |