# From evidence to an implementation brief

Work in the coordinating session. Device workers have a restricted command set. Keep reports and media in the selected OUT directory. Use the team language for observations, summary, spec and manual checks. Preserve the user's requested layout.

1. Read the final validated reports, coverage, expected and verification notes. Exclude guessed claims, ads masquerading as features, and controls that only show a placeholder. Separate unverified leads from observations. Keep an incomplete source marked partial. Never upgrade a listing to a device observation. For legacy free-form input without scout metadata, follow the same structure manually with original file references. Never invent a screenshot, package or ID to pass validation.
2. Group by behaviour and outcome using [merge](merge.md). Keep every verified source ID once, including features already in the target. Prefer the example with an observed result. For one app use one member per unique capability. Review distinct variants before merging. For important motion inspect the saved MP4 and timestamps in the parent session, e.g. use ffprobe -v error -select_streams v:0 -show_entries frame=best_effort_timestamp_time -of csv=p=0 FILE.mp4. Locate first changed and first settled frames visually. Report the difference with frame uncertainty. Never use the entire clip length as animation duration. Distinguish verified sound from a visible sound control.
3. When given a target, inspect its instructions, product navigation, search terms in relevant languages, routing, active configuration, feature code, assets and persistence. For latest main fetch origin main and inspect that exact revision via git show and git grep. Never checkout, reset, stash or merge. For a working tree note local changes. If refresh fails, label the baseline stale and hold uncertain gaps. Compare actual reachable outcomes, including equivalent flows under different names. A missing string alone proves nothing. Cite revision, relative paths and relevant symbols in findings. Use present, partial (state exactly what remains), missing, unknown (insufficient evidence) or uncompared (no target). Keep target gap separate from source observation depth.
4. Write OUT/plan.json. Start from groups.json if available. Each group needs these fields. Use language bn for Bangla, en for English. With no target, still deliver the brief with uncompared findings. For classic inventory-only requests omit this extra step.

```json
{"language":"en","baseline":"Target revision or no target supplied","features":[
 {"name":"Filter saved items","members":["reader/F003"],"best":"reader/F003",
 "gap":"partial","finding":"SavedList in src/saved.ts displays items without filters.",
 "build":"Filter the saved list by tag and clear the selection.",
 "spec":"Add a tag selector above the existing list. Keep the current selection on return. Show a clear action on empty results. Reuse the target design system.",
 "qa":["Choose a tag and verify only matching items appear.","Clear the filter and verify the complete list returns."]}
]}
```

Use the proposed spec to describe entry, layout, ordered interactions, transitions and timing, sound and mute handling, state rules, failures, accessibility, exit and persistence as applicable. Specify differences from observed behaviour explicitly. Include manual happy, alternate and failure checks with observable outcomes, plus source-vs-target comparison at equivalent states. Keep the target's design conventions and use original content. No test files. Add category when known and duplicate=true for semantic matches in the tracker. For a scoped request, mark unrelated groups as held with unknown and explain the scope.

5. Run `python3 "$F/handoff.py" --out OUT --plan OUT/plan.json` where F is this skill's scripts directory. Inspect each source flow in order. A legacy single image is insufficient for publication. Read HANDOFF.md and tracker-draft.json. The script validates evidence and groups, then renders the agent's findings. It never contacts Notion. Review each candidate, reopen any weak evidence and regenerate if needed. For other languages translate headings in the final delivery. Preserve legacy outputs.
6. Lead with outcomes, priority gaps, evidence links and remaining unknowns. Give a short progress checklist for device coverage, comparison, brief and requested publication. Mark only completed steps. Keep detailed implementation notes inside each feature.
