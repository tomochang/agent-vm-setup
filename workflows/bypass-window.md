# Bypass window — the resident agent executes, an external brain decides

Split one agent's job in two when you want a stronger model's
judgment without giving that model your accounts, inbox, or
approval surface:

- The **window** is the resident agent, run in execution-only mode.
- The **brain** is an external coding agent (the builder/reviewer
  CLIs already in the setup) that does the thinking.
- The **human's gates do not move.** External writes still pass the
  same approval the resident agent always needed.

| Role | Does | Does not |
|---|---|---|
| Human | Requests, approvals, final calls on anything ambiguous | Relay messages between window and brain |
| Window (resident agent) | Intake record; deterministic checks; fetch exactly the ranges the brain specifies; execute read/write/send mechanically per instruction; return raw data **unedited**; land results in the records repo | Choose between options, design, draft wording, reinterpret an instruction, verify meaning |
| Brain (coding agent) | Task decomposition; inspection instructions (what to fetch, which ranges); drafting; closed decisions in a typed form | Execute external writes itself — the window does that, after the gate |
| Verifier | The *other* brain plus mechanical checkers | Rebuild the work — it passes or sends back |

## One task, end to end

1. **Intake.** The window logs the request (id, channel, time) and
   acknowledges in one line — routing and an ETA, not silence.
2. **Routing** is deterministic (a skill map / search), not a
   judgment call. A map miss goes to the brain as a routing question.
3. **Collecting.** The brain issues an inspection instruction with
   fixed scope; the window executes it and returns the raw data with
   a fetch log (sources, ranges, hashes). A mechanical check
   confirms the fetch matches the instruction.
4. **Producing / verifying.** The brain returns the work product
   with a claim manifest; mechanical checkers run at the window; the
   other brain verifies meaning. Disagreement goes to the human.
5. **Execute / land.** After the human's existing approval gate (if
   the action needs one), the window executes mechanically,
   verifies by read-back, and lands the record.

## The two rules that make it work

1. **"No judgment" is a discipline, not an absence.** Some paths are
   synchronous — a counterparty's message needs a first move within
   minutes, faster than a brain round-trip. There the window runs a
   fixed set of deterministic arrival checks (already answered?
   deadline inside the window? a gate applies?) and otherwise takes
   the recorded default — `defer`, with the decision logged. The
   failure mode to design against is the window silently dropping
   something because deciding wasn't its job; a logged defer is a
   decision, silence is not.
2. **The brain never holds the pen on the outside world.** Anything
   that leaves the machine is executed by the window, mechanically,
   and read back. This keeps one auditable execution path no matter
   which brain drafted the content.

## When to adopt it

Worth it when judgment quality is the bottleneck and the resident
agent's context is the cost — or when two models disagreeing is
itself the review you want. The price is latency and discipline:
every task pays a written brief and a scoped fetch. Start with one
loop (reply drafting is a good first one), run it until the shape is
boring, then widen. Do not build a general agent framework for
this; the existing task records, checkers and gates are the
substrate — add only the checkers the loop actually needs.
