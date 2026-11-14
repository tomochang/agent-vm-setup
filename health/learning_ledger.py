#!/usr/bin/env python3
"""Learning ledger: ONE active ledger for failures and praised
patterns, with closed items archived to a log.

Unifies the failure ledger and a praise ledger: two ledgers are not
needed, and once an item is improved it belongs in the log, not in
the active file. The active file therefore holds only what still
needs a hand; history lives in the log. This supersedes
failure_ledger.py (kept in this directory for its original CLI; new
setups should use this tool).

Sides:
- failure: an occurrence is closed by a `mechanism` record (the
  structural fix). Rule: a second occurrence with no mechanism is
  UNRESOLVED and `check` keeps surfacing it.
- pattern: a praised pattern (recorded only with external evidence --
  a verbatim quote or a measured outcome, never self-assessment) is
  closed by a `promotion` record (the pattern built into a skill,
  checklist, gate or template). A pattern praised >= 2 times with no
  promotion is UNPROMOTED and `check` surfaces it, softer than a
  failure but on the same report.

Archival: recording a closing event (resolve / promote) immediately
moves that signature's whole record set from the active ledger to the
log, followed there by an `archived` marker. `sweep` does the same
for every already-closed signature (used when migrating from the old
ledgers). The log is append-only; the active file is rewritten
without the archived records. The log append happens BEFORE the
active rewrite, so a crash duplicates rather than loses records.

Records keep the legacy field shapes and gain a `side` field, so old
readers degrade gracefully:
  failure occurrence {side, kind: occurrence, signature, note, ts}
  failure mechanism  {side, kind: mechanism, signature, mechanism, ts}
  pattern entry      {side, type: entry, date, signature, praised_by,
                      quote, context, what_worked[], evidence}
  pattern promotion  {side, type: promotion, date, signature,
                      promoted_to}
  archived marker    {type: archived, side, signature, date, reason}
                     (log file only)

Optional tripwire: if LEARNING_LEDGER_RULES_FILE points at a
markdown file, `check` also reports standing-rule bullets under a
`## Standing rules` heading that carry no mechanism pointer (no
signature / gate / check / skill / template reference) as the
signature `rule-left-as-note-not-mechanism` — a rule left as a note
instead of becoming a mechanism. Unset, the tripwire is skipped.

Paths: active ledger from LEARNING_LEDGER_PATH, default
learning-ledger.jsonl in the same directory as this script. The log
sits beside it: learning-ledger.jsonl -> learning-log.jsonl (any
other name X.jsonl -> X-log.jsonl).

Usage:
  learning_ledger.py add-failure <signature> <note...>
  learning_ledger.py resolve <signature> <mechanism...>
  learning_ledger.py add-pattern <signature> --quote <text>
      [--by owner] [--context <text>] [--worked <text>]...
      [--evidence <text>] [--date YYYY-MM-DD]
  learning_ledger.py promote <signature> <promoted_to...>
  learning_ledger.py sweep
  learning_ledger.py check
  learning_ledger.py list
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone

LEDGER = os.environ.get(
    "LEARNING_LEDGER_PATH",
    os.path.join(os.path.dirname(os.path.abspath(__file__)),
                 "learning-ledger.jsonl"),
)


def log_path(ledger=None):
    ledger = ledger or LEDGER
    directory = os.path.dirname(os.path.abspath(ledger))
    name = os.path.basename(ledger)
    if name == "learning-ledger.jsonl":
        return os.path.join(directory, "learning-log.jsonl")
    stem = name[:-6] if name.endswith(".jsonl") else name
    return os.path.join(directory, stem + "-log.jsonl")


def today():
    return datetime.now().strftime("%Y-%m-%d")


def load(path=None):
    path = path or LEDGER
    records = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    records.append(json.loads(line))
    return records


def append(record, path=None):
    path = path or LEDGER
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def rewrite(records, path=None):
    path = path or LEDGER
    with open(path, "w", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def failure_status(records):
    counts, mechanized = {}, set()
    for r in records:
        if r.get("side") == "failure" and r.get("kind") == "occurrence":
            counts[r["signature"]] = counts.get(r["signature"], 0) + 1
        elif r.get("side") == "failure" and r.get("kind") == "mechanism":
            mechanized.add(r["signature"])
    unresolved = sorted(s for s, c in counts.items()
                        if c >= 2 and s not in mechanized)
    return counts, mechanized, unresolved


def pattern_status(records):
    counts, promoted = {}, set()
    for r in records:
        if r.get("side") == "pattern" and r.get("type") == "entry":
            counts[r["signature"]] = counts.get(r["signature"], 0) + 1
        elif r.get("side") == "pattern" and r.get("type") == "promotion":
            promoted.add(r["signature"])
    unpromoted = sorted(s for s, c in counts.items()
                        if c >= 2 and s not in promoted)
    return counts, promoted, unpromoted


def closed_signatures(records):
    """(side, signature) pairs that have a closing event recorded."""
    closed = set()
    for r in records:
        if r.get("side") == "failure" and r.get("kind") == "mechanism":
            closed.add(("failure", r["signature"]))
        elif r.get("side") == "pattern" and r.get("type") == "promotion":
            closed.add(("pattern", r["signature"]))
    return closed


def archive(signatures, reason):
    """Move every record of the given (side, signature) pairs from the
    active ledger to the log, each pair followed by an archived
    marker. Log first, then rewrite the active file."""
    if not signatures:
        return []
    records = load()
    moving = [r for r in records
              if (r.get("side"), r.get("signature")) in signatures]
    staying = [r for r in records
               if (r.get("side"), r.get("signature")) not in signatures]
    if not moving:
        return []
    lp = log_path()
    for (side, sig) in sorted(signatures):
        for r in moving:
            if (r.get("side"), r.get("signature")) == (side, sig):
                append(r, path=lp)
        append({"type": "archived", "side": side, "signature": sig,
                "date": today(), "reason": reason}, path=lp)
    rewrite(staying)
    return sorted(signatures)


RULES_FILE = os.environ.get("LEARNING_LEDGER_RULES_FILE", "")
NOTE_ONLY_SIGNATURE = "rule-left-as-note-not-mechanism"
POINTER_TOKENS = ("signature", "cron", "gate", "skill", "check",
                  "template", "script", "§", "pr #")


def unpointed_rules(path=RULES_FILE):
    """Standing-rule bullets in the rules file with no mechanism
    pointer. Unset, missing or unreadable yields []: the tripwire
    must never break the ledger check itself."""
    if not path:
        return []
    try:
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError:
        return []
    bad = []
    in_section = False
    for line in lines:
        if line.startswith("## "):
            in_section = line.startswith("## Standing rules")
            continue
        if in_section and line.startswith("- "):
            low = line.lower()
            if not any(tok in low for tok in POINTER_TOKENS):
                bad.append(line[2:62].rstrip())
    return bad


def check_output(records):
    _, _, unresolved = failure_status(records)
    _, _, unpromoted = pattern_status(records)
    unpointed = unpointed_rules()
    if unpointed and NOTE_ONLY_SIGNATURE not in unresolved:
        unresolved = sorted(unresolved + [NOTE_ONLY_SIGNATURE])
    ok = not unresolved and not unpromoted
    return {"ok": ok, "unresolved_failures": unresolved,
            "unpromoted_patterns": unpromoted,
            "unpointed_rules": unpointed}


def main():
    parser = argparse.ArgumentParser(prog="learning_ledger.py")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("add-failure")
    p.add_argument("signature")
    p.add_argument("note", nargs="+")

    p = sub.add_parser("resolve")
    p.add_argument("signature")
    p.add_argument("mechanism", nargs="+")

    p = sub.add_parser("add-pattern")
    p.add_argument("signature")
    p.add_argument("--quote", default="")
    p.add_argument("--by", dest="praised_by", default="owner")
    p.add_argument("--context", default="")
    p.add_argument("--worked", action="append", default=[])
    p.add_argument("--evidence", default="")
    p.add_argument("--date", default=None)

    p = sub.add_parser("promote")
    p.add_argument("signature")
    p.add_argument("promoted_to", nargs="+")

    sub.add_parser("sweep")
    sub.add_parser("check")
    sub.add_parser("list")

    args = parser.parse_args()
    records = load()

    if args.cmd == "add-failure":
        append({"side": "failure", "kind": "occurrence",
                "signature": args.signature,
                "note": " ".join(args.note),
                "ts": datetime.now(timezone.utc).isoformat()})
        counts, _, unresolved = failure_status(load())
        print(json.dumps({
            "signature": args.signature,
            "occurrences": counts[args.signature],
            "state": "mechanism_required" if args.signature in unresolved
                     else "recorded",
        }, ensure_ascii=False))
        return 0
    if args.cmd == "resolve":
        append({"side": "failure", "kind": "mechanism",
                "signature": args.signature,
                "mechanism": " ".join(args.mechanism),
                "ts": datetime.now(timezone.utc).isoformat()})
        archived = archive({("failure", args.signature)},
                           "mechanism recorded")
        print(json.dumps({"signature": args.signature, "state": "resolved",
                          "archived": bool(archived)}, ensure_ascii=False))
        return 0
    if args.cmd == "add-pattern":
        if not args.quote and not args.evidence:
            print(json.dumps({"ok": False,
                              "error": "an entry needs --quote or "
                                       "--evidence: praise is recorded "
                                       "from external evidence, never "
                                       "self-assessment"}))
            return 2
        append({"side": "pattern", "type": "entry",
                "date": args.date or today(),
                "signature": args.signature,
                "praised_by": args.praised_by,
                "quote": args.quote,
                "context": args.context,
                "what_worked": args.worked,
                "evidence": args.evidence})
        counts, _, unpromoted = pattern_status(load())
        print(json.dumps({
            "signature": args.signature,
            "occurrences": counts[args.signature],
            "state": "promotion_required" if args.signature in unpromoted
                     else "recorded",
        }, ensure_ascii=False))
        return 0
    if args.cmd == "promote":
        append({"side": "pattern", "type": "promotion",
                "date": today(),
                "signature": args.signature,
                "promoted_to": " ".join(args.promoted_to)})
        archived = archive({("pattern", args.signature)},
                           "promotion recorded")
        print(json.dumps({"signature": args.signature, "state": "promoted",
                          "archived": bool(archived)}, ensure_ascii=False))
        return 0
    if args.cmd == "sweep":
        archived = archive(closed_signatures(records),
                           "sweep: closing event already recorded")
        print(json.dumps({"archived": [list(a) for a in archived]},
                         ensure_ascii=False))
        return 0
    if args.cmd == "check":
        out = check_output(records)
        print(json.dumps(out, ensure_ascii=False))
        return 0 if out["ok"] else 1
    if args.cmd == "list":
        f_counts, mechanized, unresolved = failure_status(records)
        p_counts, promoted, unpromoted = pattern_status(records)
        log_records = load(path=log_path())
        archived = sorted({(r.get("side"), r.get("signature"))
                           for r in log_records
                           if r.get("type") == "archived"})
        print(json.dumps({
            "failure_counts": f_counts,
            "mechanized": sorted(mechanized),
            "unresolved_failures": unresolved,
            "pattern_counts": p_counts,
            "promoted": sorted(promoted),
            "unpromoted_patterns": unpromoted,
            "archived_signatures": [list(a) for a in archived],
        }, ensure_ascii=False))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
