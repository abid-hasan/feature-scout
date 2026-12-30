# Feature Scout

Study Android competitor apps and hand the team one illustrated feature report per app. Each report describes the observed steps, controls, choices, feedback, access and unfinished areas. A combined Markdown checklist and CSV show which apps share each feature and link back to a concrete example.

The default pass gives each app **20 minutes and 80 navigation actions**. It covers onboarding, the top-level sections, one example per activity mechanic, parent settings and visible plans. A focused deep pass adds evidence to the existing file.

[বাংলা গাইড](docs/USAGE.bn.md) · [Device commands](skills/feature-scout/references/device.md) · [Batch operation](skills/feature-scout/references/batch.md) · [Report fields](skills/feature-scout/references/report.md)

## Install

Use macOS or Linux, Python 3.9+, Android SDK platform-tools, and either Android Studio's Android Emulator or a phone with USB debugging. Install Android SDK Build-Tools for local APK identification. Python dependencies are all standard library. Install and sign in to the CLI you plan to use.

```sh
python3 install.py --link                          # all detected tools
python3 install.py --codex --claude --agy           # copy to selected tools
```

The installer targets ~/.agents/skills for Codex, ~/.claude/skills for Claude Code and ~/.gemini/skills for Antigravity. It backs up an unrelated existing install. Restart the CLI after installation. To remove managed installs, run `python3 install.py --uninstall`. The scripts also work directly from this folder.

## First run

The skill lists the connected phones and emulators and asks which one to use. You can also name it in your request. For a phone, read [Using a phone](skills/feature-scout/references/device.md#using-a-phone) first.

If an app needs an account, the skill signs in by itself with the first Google account on that device. It never types a password. Add `--no-sign-in` to stay signed out. [Details](skills/feature-scout/references/device.md#apps-that-need-an-account)

For an emulator, create a dedicated Google Play AVD in Android Studio. Use fictional profile data. Sign in to Play manually if using the store, keep the store language English and save the AVD. An already installed package or a supplied APK also works without Play. Use a separate emulator for every simultaneous lane.

```sh
F="$PWD/skills/feature-scout/scripts"
python3 "$F/scout.py" avds
python3 "$F/scout.py" --out research boot Pixel_Tablet
# Replace this example with the new serial printed by boot.
export SCOUT_DEVICE=emulator-5556 SCOUT_OUT="$PWD/research" SCOUT_SLUG=clock
python3 "$F/scout.py" doctor
python3 "$F/scout.py" find deskclock
```

In Claude Code or agy, ask `/feature-scout Study Clock on my dedicated emulator-5556, output research, slug clock.` or say `on my connected phone`. In Codex use `$feature-scout` or ask in ordinary language. Give the observed package ID when available. For a later pass, ask to study only the alarm settings with the same slug and output folder. The device guide includes the direct CLI commands.

## A list on three computers

Prepare one ordered CSV, JSON array or one-app-per-line text list. Use real package IDs from the Play listings. This CSV uses built-in apps as examples. The installed Clock package varies by system image.

```csv
name,package
Clock,com.google.android.deskclock
Settings,com.android.settings
Contacts,com.google.android.contacts
```

```sh
python3 "$F/batch.py" apps.csv --agent codex --devices emulator-5556 --shard 1/3 --out research --dry-run
python3 "$F/batch.py" apps.csv --agent codex --devices emulator-5556 --shard 1/3 --out research --exact-merge
```

Use 2/3 and 3/3 on the other computers with their own dedicated serials. For a single computer omit --shard. Supply --apk-dir DIR to use your APKs. After each app, batch uninstalls the studied third-party package. On an emulator that includes a copy present before the run. On a phone, apps that were already there are skipped and kept. Use --keep-installed to preserve it. Built-in system apps stay installed. The batch limits lanes by RAM, checks disk space, holds a macOS idle-sleep assertion and starts a fresh CLI process for each app. Rerun with the same output to resume. STATUS.md and batch.log show progress.

## Read and combine

```text
research/
  apps/clock.md
  apps/clock/home.png
  STATUS.md
  batch.log
  MASTER-FEATURES.md
  MASTER-FEATURES.csv
  .scout/                 local journals, previews and job logs
```

Copy each shard's apps/ contents into a common apps/ folder. Keep the images beside the matching report. Validate and create the exact-name draft with these commands.

```sh
python3 "$F/scout.py" --out combined validate
python3 "$F/scout.py" --out combined merge
```

Ask the skill to merge the reports in combined. It groups equivalent behaviours, picks the best example, writes build notes and checks that every app/feature ID appears exactly once. A normal batch does this review at the end. Use --exact-merge to defer it for individual shards. [Merge instructions](skills/feature-scout/references/merge.md)

## Runtime boundaries

The host controller talks only to the chosen device: a validated Android emulator, or a phone approved with --allow-phone. Screens with sparse accessibility expose a downscaled 10% grid. Report screenshots keep their full size and orientation. The researcher interprets a canvas visually. Motion can make a scene too unstable to target. Protected or unfamiliar screens are documented and left. Sound playback needs independent observation. Store provisioning accepts an English free Install control or records the reason it stopped. It never types credentials, buys access or downloads APKs from websites.

Permission policies and shutdown behaviour differ by CLI. Check those before leaving a machine to run on its own. [Batch settings and recovery](skills/feature-scout/references/batch.md)

## Catching missed features

Before launch, the tool spends up to 150 seconds building `apps/<slug>/expected.md` from public Play claims, release notes, listing captions, the developer site, available Android package declarations and common kids-app checks. Add the official URL in a CSV/JSON `site` field or with `start --site URL`. Unavailable sources get a reason. An unseen claim stays in **Not reached**.

`coverage.md` lists the controls on each observed screen, including visual targets registered on a game canvas. Opened and excused controls have separate lists. The final count is a measure of the run's reach. The last 15% of exploration is for incomplete features, a single restart and checking progress after creating local data. Mark a still with `mark home.png --number 3` or record silent motion clips of 1–60 seconds each within the session budget with `clip`.

```sh
python3 "$F/batch.py" apps.csv --agent codex --devices emulator-5556 --out research --verify
python3 "$F/scout.py" --out combined merge --verify --agent codex
python3 "$F/scout.py" --out combined recall combined/apps/clock.md human-clock.txt
```

Verification reserves up to 90 seconds inside a batch app's allowance. A fresh reader receives only the draft and evidence. Unsupported claims move to **Guessed** and the master file accounts for their IDs. Human findings accumulate in `learning/misses.md` under the output folder. Optional ffmpeg produces small GIFs from Android screen recordings. MP4 works without it.

The expected-list, coverage and missed-feature workflow draws on ideas from **feature-spy by farhans-codes**.

[MIT License](LICENSE)

## Compare a project and prepare a handoff

In Codex use `$feature-scout`, in Claude use `/feature-scout`. Supply a Play link or existing reports, target project and revision. Ask for an implementation brief to get HANDOFF.md and a local tracker-draft.json. See [the comparison workflow](skills/feature-scout/references/handoff.md). Run the coordinating session with a connected Notion tool and explicitly request publication to add reviewed gaps. Provide a tracker link or a local [project mapping](skills/feature-scout/references/notion.md). The standalone CLI never publishes.
