# Changelog

## Unreleased

- Removed time-of-day wording. The skill runs one app or a list of apps at any time.
- Connected phones can be used as well as emulators, after the operator chooses one and `--allow-phone` is given.
- The skill asks which device to use at the start. `devices` lists phones and emulators with their model, and batch shows a numbered list when `--devices` is missing.
- Phone safeguards: it must be unlocked and stay awake. Apps already on it are not studied without approval, and never reset or uninstalled.
- Apps that need an account are signed in with the first Google account on the device through the new `signin` command. No password is ever typed. `--no-sign-in` turns it off. Email addresses are masked in the tool output, and a screen showing one cannot be saved as a screenshot.
- The free Install button is also recognised on Play pages that offer to install on more devices.

## 1.1.1 · 2026-12-28

Fixes from the first unattended runs on a real store app.

- A trial or subscribe button on a page no longer blocks the rest of that page. Only the button itself stays off limits.
- Taps are allowed while something else on the screen is animating, as long as the chosen target has not moved.
- When back leaves the app from its root screen, the app is reopened. `restart` also works from outside the app.
- The evidence check no longer rejects a feature because earlier steps have no picture of their own.
- The expected list skips internal permissions and generic activity names.

## 1.1.0 · 2026-12-28

- Added a bounded prelaunch checklist, ranked per-screen controls and a final pass for incomplete flows, saved data and restart behaviour.
- Added marked screenshot copies and short silent GIF or MP4 evidence.
- Added independent batch and merge evidence checks, explicit guessed claims, and a human recall log in the output folder.

## 1.0.0 · 2026-12-28

- Added bounded emulator exploration with numbered elements, screenshot grids, touch gestures and incremental app reports.
- Added free Play Store and supplied-APK installation, deep passes, screenshot validation and source-traceable Markdown/CSV merging.
- Added unattended queues for Claude Code, Codex CLI and Antigravity with sharding, parallel emulators and restartable progress.
