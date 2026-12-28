# Release a version

1. Change the version in `pyproject.toml`, `desktop/package.json`, `desktop/src-tauri/Cargo.toml` and `desktop/src-tauri/tauri.conf.json`. Then run `uv lock`, `npm install` in `desktop` and `cargo check` in `desktop/src-tauri`, so the lock files match.
2. Write what is new in the [release note](../release-notes.md), and in a few lines in the [update text](../update-text.md). The app shows the short one.
3. Merge into `main` and wait until all checks are green. They do not build the app. After big changes in `desktop`, first start "Desktop app" by hand under Actions.
4. Push a tag with the same number, such as `v0.8.0`. GitHub builds everything and makes a draft release.
5. Install the app from the draft, like a new user would.
6. Publish the draft. Do not mark it as a pre-release, or installed apps will not find it.

GitHub needs the secret `TAURI_SIGNING_PRIVATE_KEY` for this. Without that key, nobody can publish updates for installed apps, so keep a safe copy.
