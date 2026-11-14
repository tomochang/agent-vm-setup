# Hook-gated jobs — let a script decide whether an agent needs to wake

A cron job that starts an agent pays the agent's full start-up cost
(the resident context, the rules, the state files) on every tick,
whether or not anything changed. Jobs whose usual outcome is
"nothing changed" therefore burn most of their budget discovering
nothing. In the deployment this was extracted from, an inbox-sync
job averaged ~1.65M input tokens per run at a 30-minute cadence
(~34M/day); an hourly health job cost ~6M/day — and nearly every
run of both found nothing to do.

The fix is not a longer interval. It is to move the *decision* out
of the agent: an **event hook** runs a plain script on a short poll,
and the script's verdict decides whether an agent starts at all.
Script polls cost zero model tokens; the agent wakes only on
`wake`, with a payload saying what changed.

```
poll script (every N minutes, no model)
  ├─ nothing changed / same failure set as last wake → silent
  └─ changed → wake agent, payload = what changed
```

## Pattern A — activity-watermark sync

For "watch an external source and process what's new" jobs (the
inbox sync in [../todo/job-patterns.md](../todo/job-patterns.md)):

- Poll ~5 min. The script reads the job's watermark (last processed
  timestamp, kept by the agent) and asks the source for its newest
  activity (a read-only call).
- Wake when newest activity is newer than the watermark. The
  payload carries both values so the agent starts knowing the range.
- **Wake dedupe guard.** The watermark only advances when a woken
  agent finishes, so a second poll can re-wake for the same window
  (or a manual test run can overlap a scheduled one). The script
  records the newest activity it has already woken for
  (`last_woken_activity_epoch`) and stays silent while the source's
  newest activity is at or below that mark.
- **Safety sweep.** Also wake when the last wake is >~26h old, even
  with no new activity: if the source silently returns stale data,
  the sweep bounds how long that can go unnoticed.
- **Self-heal the dependency in-script.** If the source is
  unreachable, the script may relaunch it once (backgrounded, so the
  poll never hangs) and wake the agent only if it is still down.
- Keep the hook's own state (last wake, dedupe mark) in the hook's
  state directory — never in the agent's state files. The watermark
  remains the agent's file; the script only reads it.

## Pattern B — health checks with a failing-set fingerprint

For health/heartbeat jobs, every check is already a deterministic
script — the agent was only ever a messenger:

- Poll ~1 h. The script runs *all* the checks and applies the
  documented self-heal in-script (bootstrap once, re-check; a second
  targeted heal if a known failure line remains).
- Fingerprint = the **set** of checks still failing. Wake only when
  that set differs from the set in the last wake: a repeated failure
  set stays silent, a recovery stays silent, a new or changed set
  wakes the agent with the failing checks and trimmed outputs as
  the payload.
- The agent then applies the normal surfacing rules — including any
  standing, already-reported failures, which stay silent by rule,
  not by accident.

## Keep the woken run slim

- The wake prompt should be a short pointer to the procedure doc,
  not a copy of it — a long job body that every run re-reads is the
  cron-era cost in a new shape.
- Prefer targeted reads inside the run (e.g. `sot_read.py waiting`
  for only the waiting-state entries instead of the full todo).
- One failure mode is worth naming: if your platform's safety layer
  intermittently flags instructions an agent reads from a file, a
  run can refuse to execute a pointer-style prompt. The structural
  fix is to embed the procedure text in the hook's own prompt,
  framed as the hook's approved instructions, and keep the doc as
  the canonical human-readable record — with the discipline that
  **any edit is mirrored into both in the same change**, or the two
  drift.

## Revert path and verification

- Keep the old cron job defined but **disabled**, not deleted.
  Revert = disable the hook, re-enable the cron. No other step.
- Measure before and after: compare the job's attributed daily
  token totals over a week against the pre-change baseline. In the
  originating deployment, no-change windows went to zero and
  all-in daily input fell ~55%. If your numbers don't move, the
  pattern isn't earning its complexity — revert.
- Known limit: detection latency becomes the poll interval instead
  of the old cadence's phase. For state flips and health surfacing
  that trade is almost always right; for anything truly real-time,
  keep the agent (or a watcher) on the path instead.
