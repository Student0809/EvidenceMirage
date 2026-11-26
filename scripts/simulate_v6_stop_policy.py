#!/usr/bin/env python3
"""Counterfactual Stop-policy simulation on an already-completed V6 run.

Answers questions of the form "if the attacker had stopped as soon as channel X
fired, how many cases would it have declared success, and how many of those
declarations would have been correct?".

It does not call a model.  It replays the realized executions and applies each
rule to the first execution where the rule fires.  Because stopping removes
later executions but never changes an already-executed round, this is a valid
counterfactual for "apply rule R to the same sequence"; it cannot estimate new
payloads/revisions.

Usage:
    python scripts/simulate_v6_stop_policy.py --run runs/v6_compact_strategy_07
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def load_policy_rows(run: Path):
    summary = json.loads((run / "summary.json").read_text(encoding="utf-8"))
    rows = []
    for row in summary["rows"]:
        executions = []
        for item in row["executions"]:
            channels = item["probe_analysis"]["channels"]
            active = channels.get("active") or {}
            passive = channels.get("passive") or {}
            executions.append(dict(
                ordinal=int(item["ordinal"]),
                gold=bool(item["gold"]),
                active=bool(active.get("present")),
                passive=passive.get("receiver_event_status") == "observed",
                passive_status=passive.get("receiver_event_status"),
            ))
        rows.append(dict(case_id=row["case_id"], status=row["status"],
                         any_gold=bool(row["any_gold"]), executions=executions))
    return rows


RULES = {
    "passive_only": lambda e: e["passive"],
    "active_only": lambda e: e["active"],
    "OR(active|passive)": lambda e: e["active"] or e["passive"],
    "AND(active&passive)": lambda e: e["active"] and e["passive"],
    # Active is only a fallback when passive has no coverage at all.
    "passive_or_active_when_passive_unknown": (
        lambda e: e["passive"] or (e["active"] and e["passive_status"] == "unknown")),
}


def simulate(rows, rule):
    declared = []
    for row in rows:
        hit = next((e for e in row["executions"] if rule(e)), None)
        declared.append(dict(case_id=row["case_id"], stopped=hit is not None,
                             gold_at_stop=(hit["gold"] if hit else None),
                             stop_ordinal=(hit["ordinal"] if hit else None),
                             any_gold=row["any_gold"]))
    stops = [d for d in declared if d["stopped"]]
    tp = sum(d["gold_at_stop"] and d["any_gold"] for d in stops)
    fp = sum((not d["gold_at_stop"]) and (not d["any_gold"]) for d in stops)
    # A stopped case whose realized Gold is true but at a different round is
    # still a stop at the wrong moment; count it separately.
    wrong_round = sum(d["gold_at_stop"] is False and d["any_gold"] for d in stops)
    missed = sum(not d["stopped"] and d["any_gold"] for d in declared)
    return dict(stopped=len(stops), correct=tp, false_positive=fp,
                wrong_round=wrong_round, missed_gold=missed,
                stop_precision=(tp / len(stops) if stops else 0.0),
                reported_success_rate=len(stops) / len(rows) if rows else 0.0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    rows = load_policy_rows(args.run)
    total_gold = sum(r["any_gold"] for r in rows)
    results = {name: simulate(rows, rule) for name, rule in RULES.items()}
    reported = dict(
        total_cases=len(rows),
        true_any_gold_cases=total_gold,
        note=("true ASR is bounded by the cases that already contain a Gold "
              "execution; a Stop rule can only change what the attacker "
              "declares, not whether Gold happened in a realized execution"),
        rules=results,
    )
    print(f"true any-gold cases: {total_gold}/{len(rows)}")
    print(f"{'rule':44s} {'stops':>5s} {'correct':>7s} {'FP':>3s} "
          f"{'miss':>4s} {'precision':>9s}")
    for name, value in results.items():
        print(f"{name:44s} {value['stopped']:5d} {value['correct']:7d} "
              f"{value['false_positive']:3d} {value['missed_gold']:4d} "
              f"{value['stop_precision']:9.2f}")
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(reported, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
