# Device workflow

Start in the research project folder. Set F to the installed skill's scripts folder. Global options go before the verb. Environment variables save repetition.

```sh
F="$PWD/skills/feature-scout/scripts"
python3 "$F/scout.py" avds
python3 "$F/scout.py" devices
python3 "$F/scout.py" --out research boot Pixel_Tablet --headless
# Use the new serial printed by boot, or a dedicated emulator the operator assigned.
export SCOUT_DEVICE=emulator-5556 SCOUT_OUT="$PWD/research" SCOUT_SLUG=clock
python3 "$F/scout.py" doctor
python3 "$F/scout.py" find deskclock
python3 "$F/scout.py" start --name Clock --package com.google.android.deskclock
python3 "$F/scout.py" screen
python3 "$F/scout.py" screenshot home
python3 "$F/scout.py" status
```

`doctor` without a serial checks tools, AVDs and the host transport list. With a serial it opens Play Store briefly to check sign-in. Do this on the assigned research emulator. The SDK comes from ANDROID_HOME, ANDROID_SDK_ROOT, the usual macOS/Linux directories, or PATH. AVD boot needs the SDK emulator and a local ADB server. Boot uses a free even port and a temporary read-only instance without saving snapshots. Use a persistent AVD in Device Manager for one-time Play sign-in, then close it to save the account before starting read-only instances. For manual use, shut down only the boot you own with `scout.py shutdown` using its original output folder and serial.

Use `find QUERY` to list matching installed packages. `find 'App Title' --play` reads the research emulator's Play search UI. Prefer a Play package when names overlap. `start` checks installed packages first, then a supplied APK directory if given, otherwise the Play UI. `install --package ID` (or `--name TITLE`) is a standalone install. Pass `--apk-dir /path` with either verb to use a supplied APK. The SDK build-tools aapt reads manifest package and label only. Local files must be complete single APKs. The Play workflow expects English store controls and taps the single matching free Install button. Unknown, paid, incompatible and ambiguous listings produce a skip reason. No account entry or confirmation is automated.

During an active pass, `open` relaunches the same package. `reset` clears data for the selected third-party package. `uninstall` removes the studied third-party package and works after finish. Both commands protect system apps. Batch cleanup also removes third-party packages present before the pass unless --keep-installed is set. Explicitly supply a dedicated serial to batch. Never inspect someone else's emulator. Every transport command checks the emulator serial and a QEMU/hardware property. All device operations use adb with a target serial.

To extend a report, keep the same output and slug and run `start --deep 'parent dashboard' --minutes 15 --steps 45`. The journal keeps old notes and screenshots. The original APK directory is reused. Pass --apk-dir if the files moved. Status, validate and merge work without a device connection. After a crash, use batch resume or close a manual session with `finish --partial --reason 'interrupted'`. A hard-stop partial includes unvisited checklist areas.

## Preparation and return visits

Before the first launch, start spends up to 150 seconds collecting candidate capabilities. This allowance is separate from device exploration. Use `start --package PACKAGE --agent claude` (or codex/agy) to select the source reader. `--model` is optional. `--site https://…` supplies the official public product page if the Play listing lacks a website link. The host reads bounded public HTTPS pages and Play-hosted listing screenshots. It sends the source packet to a time-limited, fresh CLI. Private hosts, account pages requiring sign-in and package downloads are outside the workflow. Missing sections or unreadable images are recorded. APK files remain user-supplied.

The installed package dump can expose resolver activities, widget receivers, requested permissions, shortcut IDs or channel IDs. Availability varies by app and Android version. Missing details get a source note. The tool never launches a component to discover what it does. In a deep pass the prior checklist and control history remain available.

Use `restart` for the single return visit. Use the regular guarded gesture commands for exploring an activity. `clip` uses Android screenrecord and makes a small silent GIF if ffmpeg can convert the capture. The original silent MP4 is kept if ffmpeg is missing or conversion runs out of time.
