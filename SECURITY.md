# Report a security problem

Please do not open a public issue. Use the private form: **[Report a vulnerability](https://github.com/nafis0x/tooldock/security/advisories/new)**. Only the people who maintain ToolDock can see it.

Tell us what happened, how to repeat it, and which version and system you use. Do not send real passwords or private documents.

This is a small project, so an answer can take a few days. We will tell you when it is fixed, and thank you in the release note if you like.

Only the newest version gets fixes.

## What we want to know most

- An AI app or website can read files outside the allowed folders.
- A command runs without your permission, or a website can run commands.
- Someone can connect a website without the pairing code.
- ToolDock shows a password or key that it should hide.
- An update that we did not sign can be installed.

## What is already known

- Commands that you allow are not in a sandbox. They have the same access to your computer as you.
- ToolDock hides only common kinds of passwords and keys in the output.
- Nobody outside the project has checked the [website connection](docs/project/browser-security.md) yet.
