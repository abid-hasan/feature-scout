# Device workflow

Start in the research project folder. Resolve F from this SKILL.md, e.g. "$HOME/.agents/skills/feature-scout/scripts" in Codex or "$HOME/.claude/skills/feature-scout/scripts" in Claude. The example below assumes a repository checkout. Global options go before the verb. Environment variables save repetition.

```sh
F="$PWD/skills/feature-scout/scripts"
python3 "$F/scout.py" avds
python3 "$F/scout.py" devices
python3 "$F/scout.py" --out research boot Pixel_Tablet --headless
# Use the new serial printed by boot, or the device the operator chose.
export SCOUT_DEVICE=emulator-5556 SCOUT_OUT="$PWD/research" SCOUT_SLUG=clock
python3 "$F/scout.py" doctor
python3 "$F/scout.py" find deskclock
python3 "$F/scout.py" start --name Clock --package com.google.android.deskclock
python3 "$F/scout.py" screen
python3 "$F/scout.py" screenshot home
python3 "$F/scout.py" status
```

`doctor` without a serial checks tools, AVDs and the host transport list. With a serial it opens Play Store briefly to check sign-in. Do this on the chosen device. `devices` lists phones and emulators with their model, without sending them a command. The SDK comes from ANDROID_HOME, ANDROID_SDK_ROOT, the usual macOS/Linux directories, or PATH. AVD boot needs the SDK emulator and a local ADB server. Boot uses a free even port and a temporary read-only instance without saving snapshots. Use a persistent AVD in Device Manager for one-time Play sign-in, then close it to save the account before starting read-only instances. For manual use, shut down only the boot you own with `scout.py shutdown` using its original output folder and serial.

Use `find QUERY` to list matching installed packages. `find 'App Title' --play` reads the chosen device's Play search UI. Prefer a Play package when names overlap. `start` checks installed packages first, then a supplied APK directory if given, otherwise the Play UI. `install --package ID` (or `--name TITLE`) is a standalone install. Pass `--apk-dir /path` with either verb to use a supplied APK. The SDK build-tools aapt reads manifest package and label only. Local files must be complete single APKs. The Play workflow expects English store controls and taps the single matching free Install button. Unknown, paid, incompatible and ambiguous listings produce a skip reason. No account entry or confirmation is automated.

During an active pass, `open` relaunches the same package. `reset` clears data for the selected third-party package. `uninstall` removes the studied third-party package and works after finish. Both commands protect system apps. Batch cleanup also removes third-party packages present before the pass unless --keep-installed is set. Explicitly supply the chosen serial to batch. Never inspect someone else's device. An emulator serial must also pass a QEMU/hardware check. Any other serial counts as a phone. All device operations use adb with a target serial.

## Using a phone

A phone can run apps that refuse to install on an emulator. It also holds somebody's accounts, messages and payment method. Use it only when the operator chose it. A spare phone with its own Google account is safest, because apps that need an account are signed in with the first Google account on the phone.

Ask the operator to do these steps. The tool checks the last one, and never changes a phone setting itself.

- Turn on USB debugging and accept the prompt on the phone. Some brands need more: Xiaomi, Redmi and Poco also need "USB debugging (Security settings)" for taps and "Install via USB" for APKs.
- In Play Store, require verification for every purchase.
- Keep the phone unlocked and charging, with Developer options > Stay awake on, or a screen timeout of 5 minutes or more.
- Optional: turn on Do Not Disturb. A notification that pops up can otherwise appear in a screenshot.

```sh
python3 "$F/scout.py" --device SERIAL --allow-phone start --name Clock --package com.example.clock
```

The session remembers the approval, so later commands on the same slug do not need the flag. Standalone doctor, find and install do.

An app that was already on the phone may show personal data. `start` stops and says so. Ask the operator, then use `start --deep AREA --use-installed` on the same slug if they agree. Uninstall and `reset` work only on an app this tool installed. Nobody should use the phone during the run.

## Apps that need an account

`signin` presses a sign-in, sign-up or Google button in the app, picks the first account in the Google chooser and accepts the basic name, email and picture step. It works the same on an emulator and a phone. It never types a password, and stops when Google asks for one, for verification, or for access to things like Drive or contacts. Facebook, Apple, email forms and sign-in inside a browser page are not supported. The Google screens need to be in English.

This creates an account in the studied app. Uninstalling the app does not delete it. The operator can remove the link in their Google Account under third-party connections. Use `start --no-sign-in`, or the same flag in batch, to stay signed out.

To extend a report, keep the same output and slug and run `start --deep 'parent dashboard' --minutes 15 --steps 45`. The journal keeps old notes and screenshots. The original APK directory is reused. Pass --apk-dir if the files moved. Status, validate and merge work without a device connection. After a crash, use batch resume or close a manual session with `finish --partial --reason 'interrupted'`. A hard-stop partial includes unvisited checklist areas.

## Preparation and return visits

Before the first launch, start spends up to 150 seconds collecting candidate capabilities. This allowance is separate from device exploration. Use `start --package PACKAGE --agent claude` (or codex/agy) to select the source reader. `--model` is optional. `--site https://…` supplies the official public product page if the Play listing lacks a website link. The host reads bounded public HTTPS pages and Play-hosted listing screenshots. It sends the source packet to a time-limited, fresh CLI. Private hosts, account pages requiring sign-in and package downloads are outside the workflow. Missing sections or unreadable images are recorded. APK files remain user-supplied.

The installed package dump can expose resolver activities, widget receivers, requested permissions, shortcut IDs or channel IDs. Availability varies by app and Android version. Missing details get a source note. The tool never launches a component to discover what it does. In a deep pass the prior checklist and control history remain available.

Use `restart` for the single return visit. Use the regular guarded gesture commands for exploring an activity. `clip` uses Android screenrecord and makes a small silent GIF if ffmpeg can convert the capture. The original silent MP4 is kept if ffmpeg is missing or conversion runs out of time.
