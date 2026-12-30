# Running a list of apps

Use macOS or Linux, Python 3.9+, Android SDK and a locally authenticated CLI. If not already specified, ask the operator which devices to use and pass them with --devices. In a terminal, leaving it out shows a numbered list to choose from. Give each emulator a dedicated profile with fictional data. Inspect the plan before starting the queue.

```sh
python3 skills/feature-scout/scripts/batch.py apps.csv --agent codex --devices emulator-5556 --shard 1/3 --out research --dry-run
python3 skills/feature-scout/scripts/batch.py apps.csv --agent codex --devices emulator-5556 --shard 1/3 --out research
```

Supported inputs are UTF-8 CSV with name and/or package columns, a JSON array of strings or objects with those keys, and plain text with one title or package per line. Blank lines and lines starting with # are ignored in plain text. Use a single row per app and supply its package when possible. All computers must use exactly the same ordered list. Shard K/N takes rows K, K+N, K+2N, etc. Use local output directories on each Mac. Copy their distinct apps folders together after the run.

`--devices emulator-5556 emulator-5558` runs one app at a time per serial. The worker count reserves 4 GiB for the host and allows about 4 GiB per worker, with a maximum of four. Assign a device to only one batch, even across different output directories. The output lock guards one runner per output directory. Use AC power and leave the lid open. macOS caffeinate prevents idle sleep while the queue is running.

Use `--minutes 20 --steps 80`, `--agent claude|codex|agy`, optional `--model ID`, `--apk-dir DIR`, `--language English|Bangla` and `--keep-installed` as needed. After each pass the queue uninstalls the studied third-party package, including an existing install on an emulator. System apps stay installed. A phone needs `--allow-phone` and the setup in [Using a phone](device.md#using-a-phone). Apps already on a phone are skipped and never uninstalled. It stops on a provider usage-limit message. `--limit-wait 30` pauses a rate-limited lane for 30 minutes before trying again. Ctrl-C ends the wait. `--min-free-gb 3` is the disk reserve, checked during each job. Logs and images may need more space for long lists.

## Permissions

The runner prints its policy before doing device work. A host controller owns the SDK, evidence folder and per-app budget. The CLI receives a fresh job folder, a small command client and a screenshot preview. Commands cross a local file mailbox. The controller parses an allowlist, binds the package/output/serial, and rechecks screen identity on input. Each CLI receives its prompt as an argument with stdin closed. Check the installed CLI's help for these flags. The job log records unsupported flags.

| CLI | Unattended settings |
|---|---|
| Claude Code | Print mode, restricted, dontAsk, Read and the scoped Python client command, with an empty MCP configuration. |
| Codex CLI | exec, workspace-write, no approval prompts, ephemeral, ignore user config and exec rules. It needs local writes to send mailbox requests. The merge review uses read-only. |
| Antigravity | Print mode, auto, terminal sandbox and an embedded server. It uses native image reading and the job's local client. |

Claude's command allowlist is narrower than the workspace-shell permissions available in Codex and agy. The prompt limits all three to the client and preview. A CLI's sandbox, managed policy or version may deny the client. The batch records that failure. There is no automatic escalation. Use only a dedicated research machine/user and device data suitable for the chosen model provider.

## Resuming

STATUS.md shows queued, running, completed, skipped, quota, interrupted and failed work. batch.log keeps transitions. Detailed CLI output is under .scout/SLUG/jobs/run-*/cli.log. The file worker.log records launch failures. The runner kills the job process group on timeout or interruption, includes discoverable child groups, and retries a crashed session once within the same budget. ADB's host server is shared and stays up. Ctrl-C stops scheduling, closes jobs, saves evidence and attempts cleanup. A force kill or machine power loss can require cleaning up an install on the assigned device. Unknown in-flight name-only installs may need a manual check.

Rerun the same command and output to continue. Valid finished, budget-limited, partial and recorded skips are final for that queue. Interrupted or quota-limited work resumes from its journal. To revisit a specific skipped or partial app use start --deep. If a previous install still needs removal, include its original serial. Keep .scout with local reports for deep passes. Only apps/ is required for a merge.

At queue completion the runner creates MASTER-FEATURES.md and .csv, then asks the chosen CLI to review semantic groups. Every source ID must appear exactly once. If the review fails, the exact-name version stays usable and STATUS.md records the reason. Use --exact-merge on individual shards to save the extra model call and review after combining all three.

Each row may include an optional site column containing the official public HTTPS product page. The initial checklist gets at most 150 seconds outside the exploration allowance. The batch uses the selected CLI/model to read the listing, release notes, caption images and developer page. Generic checks and available package declarations survive a source failure. A sign-in screen ends that attempt.

Pass --verify to reserve 10% of the per-app time, capped at 90 seconds, for a separate evidence reader. For a 20-minute app, exploration gets 18 minutes 30 seconds and the review gets up to 90 seconds. Reserve the last 15% of exploration for unfinished flows, seeded data and one restart. When review time expires, the draft stays available and STATUS.md records the incomplete review. Already finished reports can be checked offline on a rerun. Matching evidence packets reuse their saved verdict.
