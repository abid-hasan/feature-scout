# Reporting an observation

Use the same command prefix as for screen. Keep facts and actions specific enough to implement an original interaction. Log along the way. The tool generates the headings, feature IDs, links and elapsed time.

```sh
screenshot activity-picker
log screen 'Activity picker' 'Home > Play > Choose activity. Back returns home.' activity-picker.png
log feature '{"name":"Choose an activity","steps":["Open Play from home","Open the category menu","Choose Shapes to filter the cards"],"elements":"Play tile, category menu, activity cards","states":"Menu closed, menu open, Shapes selected","dropdown":"All, Shapes, Letters","defaults":"All is selected on first entry","popups":"Not observed","screenshot":"activity-picker.png","access":"Available without purchase on this install"}'
log note 'Content inventory' 'Six shape cards visible on the first page. Total unknown.'
log note 'UI ideas worth noting' 'Large drop targets could be useful for younger children.' --inferred
log step 'Back returned to the same filtered picker.'
log covered 'home and top-level sections'
log note 'Not reached' 'The rhythm game stayed on its loading screen.'
finish --partial --reason 'Reviewed picker and matching. Rhythm game did not load.'
```

These are syntax examples only. Record the actual app. Every feature needs a unique ID (assigned automatically), a nonempty name, ordered steps, controls, states, access status and a real full-size screenshot. Capture entry, expanded dropdown, popup or result as additional named screens when needed. Use a new name for each image. Never overwrite an earlier pass. Access can be free as observed, locked as observed, or unknown. A lock icon does not establish a price.

Write observed counts with units, and copy only short exact plan prices, periods and necessary labels. Put interpretation in a separate `log note ... --inferred` entry. A missing observation stays "Not observed." Absence of evidence never means a feature is absent. Do not invent prices, counts, audio, journeys or screenshots.

`log note` accepts the following section names. Use the matching label from this list — Content inventory, Games and activities, Parental gate and parent area, Plans and prices, Onboarding, Sound and music, Ads or upsell in child screens, UI ideas worth noting, Problems, Not reached. Use each relevant section even if its evidence also appears in a feature. `log covered` accepts `onboarding`, `home and top-level sections`, `one example per activity type`, `parent area, settings and profiles`, or `plans and prices`. Mark only the work actually done. For blocked/irrelevant areas explain why in Not reached.

`status` shows remaining time and actions. `finish` validates and closes the pass. Use `--partial` when coverage is incomplete. In batch, call finish before writing any final chat summary. Keep images containing personal information out of the report.

## Coverage, confidence and human findings

The app's evidence folder also contains expected.md and coverage.md. Facts links both and reports the number of opened or excused targets out of all registered targets. Read the separate opened, excused and unopened lists when comparing coverage. Unseen expected entries explain what remains in Not reached. A feature may have depth partial when its name and entry screen were seen but a later state was missed.

An optional independent evidence review moves an unsupported feature or observation into Guessed with its original ID and explanation. The master list excludes guessed features and names their IDs. The review packet contains the draft, claims index, checklist, coverage and actual images. It omits conversation history, CLI logs and journals.

After a person explores the same app, put one capability per line in a UTF-8 text file. Run `scout.py --out OUT recall OUT/apps/SLUG.md HUMAN.txt`. Use `human wording | exact observed feature name` or `human wording | F003` to supply a known equivalent. Matching normalizes case, punctuation and spacing. Only observed feature entries count. The command prints found and missed rows and adds each distinct miss to OUT/learning/misses.md. The team can append its own notes there. When the same slug is studied again, recorded human misses return as expected leads.

## Feature detail for implementation

For every new feature include these optional JSON fields in the same log feature object. Older reports remain readable. Use short plain text in the requested language. Use "Not observed." for unknowns. Keep proposals outside observations.

- summary — user outcome in one sentence. rules — triggers, conditions, calculations, data changes, persistence and reset.
- motion — element, trigger, direction, scale/opacity, sequencing, interruption and resulting state. timing — observed duration, delay, loop, method and uncertainty. Use approximate language unless measured.
- audio — cue, speech vs effect, trigger, stop/replay, mute behaviour and how verified. haptics — touch feedback only when confirmed. Silent video, speaker icons and accessibility labels do not prove audible output. Use authorized playback evidence when available. Never capture microphone, credentials or unrelated audio.
- recovery — empty/error, validation, retry, cancel, back and resume. limits — states not reached and why.
- clip — optional saved label without extension, e.g. "picker-open". Only reference a successful recording. Record other states as named screens or additional clips and list their labels in motion. Include entry and outcome evidence for complex flows.

For any app category, interpret the fixed legacy headings as applicable. Use Content inventory for core workflows, Games and activities for interactive tasks, parent area for settings, roles and profiles. Record inapplicable coverage explicitly. Check child-specific areas only where present. Use a safe reversible example per distinct workflow, including a failure path where practical. Avoid real uploads, purchases, messages or changes to shared data.

## Required ordered feature evidence

Every feature gets an ordered sequence inside that feature, including every meaningful interaction and its visible result. A dashboard tile is navigation context only. Never count home, store, menu-only, loading, ads, target-app screens or duplicate frames as proof. Inspect the actual pixels and the focused package. Keep unrelated screens out of the sequence. A single screenshot is partial even if a page contains several controls.

Use screenshot for each state. Pass the first inner screen as screenshot and include flow and reviewed in log feature. Example JSON fields for a reader:

```json
{
  "screenshot": "reader-open.png",
  "flow": [
    {"stage":"inside","shot":"reader-open.png","caption":"The story opens with the default type size."},
    {"stage":"action","shot":"size-panel.png","caption":"Tap Aa to see the size choices."},
    {"stage":"result","shot":"large-text.png","caption":"Large reflows this paragraph."},
    {"stage":"return","shot":"size-restored.png","caption":"Reopening keeps the selected size."}
  ],
  "reviewed": true
}
```

Use inside first, then action, then result. Repeat stages as needed. Add alternate, retry and return for distinct branches, errors, restart or persistence. Capture tab and mode changes, validation, selection feedback, completion and back behaviour where applicable. For a game include setup, first round, miss, correct answer, score, end screen and replay. For a list include the opened item, a different selection and what happens on return. For playback include playing and stopped controls. For animation capture before, during and after, plus a clip when safe. Never create artificial screens to reach a count.

Set reviewed true only after visually checking every screenshot in order against the steps, with all relevant branches covered. Otherwise set depth partial and state the missing steps in limits. Re-log the same feature ID with the entire sequence on a deep pass. Legacy single-image reports remain readable but require new evidence before publication. On a truly static one-screen feature, preserve the single image and describe the limitation. Never invent interactions.
