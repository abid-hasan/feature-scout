# Feature Scout

**Give your AI agent an Android app. Get a screenshot guide to its features and a checklist of what your project is missing.**

Works with **Codex**, **Claude Code** and **Antigravity** on macOS and Linux. You can audit one screen, explore a whole app or compare several apps.

[বাংলা গাইড](docs/USAGE.bn.md) · [First audit](#run-your-first-audit) · [Example prompts](#example-prompts) · [Results](#where-to-find-your-results)

## Set up once

**Already see Feature Scout in your agent’s skills?** [Skip to your first audit](#run-your-first-audit).

If you use an Android development machine, you may already have everything you need.

- **On your computer** — a signed-in agent CLI, Git and Python 3.9 or newer. No `pip install` or virtual environment is needed.
- **For a live audit** — Android Platform Tools (`adb`) and **one** test device. Use a running emulator **or** a USB-debugging phone. Existing reports can be reviewed without a device.

Run this once in Terminal.

```sh
git clone https://github.com/abid-hasan/feature-scout.git
cd feature-scout
python3 install.py --link
```

The last command links the skill folder to the supported agent CLIs it finds. It installs no Python packages. Keep the folder in place and open a new agent session. If you already cloned the repo, run only the last command from its root.

<details>
<summary>Why Python? Do I need any other tools?</summary>

Python runs the device controls, saves evidence and builds the reports. Your agent calls these scripts for you. The setup command only registers the skill.

| If you want to… | You need… |
| --- | --- |
| Use an app already on the emulator | Its app name or Android package ID |
| Get a free app from Google Play | A test device signed in to Play with the store in English |
| Identify a local APK | Android SDK Build-Tools |
| Save a GIF alongside an MP4 | FFmpeg |
| Publish to Notion | A connected Notion tool with access to the tracker |

To link only one agent, use `python3 install.py --codex --link` or replace `--codex` with `--claude` or `--agy`. These are alternatives. To update a linked skill, run `git pull --ff-only` inside the repo and reopen the agent. To remove managed links, run `python3 install.py --uninstall`.

</details>

## Run your first audit

1. Start a test emulator or connect an unlocked [test phone](skills/feature-scout/references/device.md#using-a-phone).
2. Open the project you want to compare in your agent. Paste the prompt below **in chat**. Replace `<Play Store URL>` with a real link or the name of an installed app.
3. Choose a device when asked. The agent will explore the app and show you where it saved the report.

**Codex**

```text
$feature-scout Explore <Play Store URL> on my test emulator.
Stay signed out and keep the app installed. Save the report in research/.
Show me the main features, screenshots and anything you couldn't verify.
```

**Claude Code or Antigravity** — use the same prompt starting with `/feature-scout`.

> **Use a test device.** By default, an app that requires login can use the device’s first Google account. Cleanup can remove third-party apps from an emulator, including previously installed copies. The example above asks to skip sign-in and keep the app. The skill never enters passwords, pays or starts trials.

## Example prompts

| Goal | Ask your agent |
| --- | --- |
| Study one flow | Explore only the search filters in the installed app. Show the default state, an empty result, and what happens after clearing filters. |
| Compare with your code | Compare the report in research/ with the latest origin/main. List what exists, what is partial, and what is missing. Cite the relevant files. |
| Prepare a feature brief | For each missing feature, give me a short summary followed by screen flow, animation details, error handling and manual QA checks. |
| Review several apps | Audit the apps in apps.csv on my phone and emulator in parallel. Stay signed out, keep them installed and combine duplicate features. |
| Add to Notion | Add only confirmed gaps to this Notion tracker: <tracker URL>. Check for duplicates first and include source links and screenshots. |

You can also ask in Bangla.

> `$feature-scout` এই অ্যাপটা এমুলেটরে দেখে আমাদের main ব্রাঞ্চের সঙ্গে মেলাও। মিসিং ফিচারগুলোর স্ক্রিনশট আর কাজের ধাপ বাংলায় দাও।

## Where to find your results

If you chose `research/`, open the matching file there.

| File | What you get |
| --- | --- |
| `apps/<app>.md` | Ordered screenshots from inside each feature, with actions, outcomes and missing steps |
| `apps/<app>/` | Screenshots, any recorded clips, and a list of what was checked or missed |
| `HANDOFF.md` | A short summary and detailed implementation notes for a comparison or brief |
| `tracker-draft.json` | Proposed tracker entries for review before publishing |
| `MASTER-FEATURES.md` and `.csv` | A combined list after merging multiple reports |
| `STATUS.md` | Progress during a batch run |

A default pass allows **20 minutes or 80 navigation actions per app**, whichever comes first. Ask for a deeper pass using the same report folder to revisit missed screens. A menu tile alone stays incomplete. Ask for a screenshot audit to fill gaps in existing tracker entries. Clips are silent. The report flags unverified behaviour.

**Notion is optional.** Results stay local unless you explicitly ask the agent to publish. The standalone scripts never write to Notion.

## More guides

[Device controls](skills/feature-scout/references/device.md) · [Batch runs and recovery](skills/feature-scout/references/batch.md) · [Report format](skills/feature-scout/references/report.md) · [Merge reports](skills/feature-scout/references/merge.md) · [Project comparison](skills/feature-scout/references/handoff.md) · [Notion](skills/feature-scout/references/notion.md)

The coverage and missed-feature workflow draws on ideas from **feature-spy by farhans-codes**. [MIT License](LICENSE)
