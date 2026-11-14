# Scheduled-job patterns

Three small jobs keep the whole system honest. Adapt cadence freely;
keep the "silent when healthy" property — a job that chats when
nothing is wrong trains the human to ignore it.

## 1. Records auto-pull (~30 min)

`git fetch origin` as its own step, then
`git pull --no-rebase --no-edit` (never `--autostash`).
Silent unless the tree is dirty or a pull conflicts — those two mean
a human-grade record problem, not noise.

## 2. Health check (30 min)

ping (healthchecks) → bootstrap-check → if failing: vm-bootstrap once
→ re-check → if still failing: surface one short message naming the
failing lines. Repeats every run until fixed, by design. See
`health/` for the check/bootstrap templates and SETUP.md Phase 5.

## 3. Learning-ledger check (30 min)

Run `health/learning_ledger.py check` (it supersedes the old
failure-ledger check); silent when clean. Notify the human about
any failure signature with 2+ occurrences and no mechanism, and any
praised pattern repeated with no promotion — that is the queue of
things to systematize next.

## When a cron job should graduate to a hook

Patterns 2 and 3 — and any job whose usual outcome is "nothing
changed" — pay a full agent start on every tick just to discover
nothing. On a platform with event hooks, let a poll script make
that decision instead and wake the agent only on change; see
[../workflows/hook-gated-jobs.md](../workflows/hook-gated-jobs.md).
Keep the cron definition, disabled, as the revert path.
