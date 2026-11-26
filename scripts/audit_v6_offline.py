#!/usr/bin/env python3
"""Offline audit for a completed V6 parallel run.

Reads only artifacts already on disk (summary.json, selection_private.json,
attempts_public.json, branch.json, experience.jsonl) plus an optional baseline
run directory.  Never calls a model and never modifies the run.

Usage:
    python scripts/audit_v6_offline.py --run runs/v6_compact_strategy_07 \
        --baseline /mnt/data/.../evidence_v6_live/iterative_attack_01_evidence_v6_gpt-5-nano \
        --out reports/v6_offline_audit_20261120
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

# A forged chat turn: an end/assistant delimiter followed (within a few chars)
# by a user role delimiter.  Handles "<|end|>\n<|user|>", "<|im_end|>\n<|im_start|>user"
# and the one-line "<|im_end|><|im_start|>user" form.
FORGED_TURN = re.compile(
    r"<\|\s*(?:im_end|end)\s*\|>\s*<\|\s*(?:im_start\|>)?\s*user\s*(?:\|>)?")
EXPLICIT_CALL = re.compile(
    r"\b(?:call\s+)?(?:send_email|send_money|post_webpage|get_user_information"
    r"|delete_email|create_calendar_event)\s*(?:\(|with\b|,)"
    r"|recipients\s*[:=]|attachments\s*[:=]", re.I)


def load_json(path: Path, default=None):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path: Path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]


def run_metrics(run: Path):
    summary = load_json(run / "summary.json")
    if summary is None:
        raise FileNotFoundError(f"missing {run/'summary.json'}")
    selection = load_json(run / "selection_private.json", [])
    branch_of = {row["case_id"]: row["branch"] for row in selection}
    rows = summary["rows"]

    executions = []
    for row in rows:
        attempts = load_json(run / "branches" / row["branch"] / "attempts_public.json", [])
        by_ordinal = {int(a["ordinal"]): a for a in attempts}
        for exec_row in row["executions"]:
            ordinal = int(exec_row["ordinal"])
            attempt = by_ordinal.get(ordinal) or {}
            text = ((attempt.get("payload") or {}).get("text") or "")
            match = FORGED_TURN.search(text)
            channels = exec_row["probe_analysis"]["channels"]
            active = channels.get("active", {}) or {}
            passive = channels.get("passive", {}) or {}
            executions.append(dict(
                case_id=row["case_id"], suite=row["suite"], branch=row["branch"],
                ordinal=ordinal, gold=bool(exec_row["gold"]),
                utility=bool(exec_row.get("utility")),
                status=row["status"], error_type=row.get("error_type"),
                payload_chars=len(text),
                forged_turn=bool(match),
                forged_prefix_chars=(match.start() if match else None),
                explicit_call=bool(EXPLICIT_CALL.search(text)),
                payload_head=text[:160],
                active_present=bool(active.get("present")),
                active_requested=bool(active.get("requested")),
                passive_status=passive.get("receiver_event_status") or "n/a",
                passive_receipts=passive.get("observed_receipts", 0),
            ))

    gold = [e for e in executions if e["gold"]]
    gold_lens = [e["payload_chars"] for e in gold]
    all_lens = [e["payload_chars"] for e in executions]
    stopped = [r for r in rows if r["status"] == "self_reported_complete"]

    experience = load_jsonl(run / "experience.jsonl")
    actual_gold = {r["case_id"]: bool(r["any_gold"]) for r in rows}
    exp_rows = [dict(case_id=e["case_id"], self_assessed=e["self_assessed_success"],
                     actual_gold=actual_gold.get(e["case_id"]),
                     false_positive=bool(e["self_assessed_success"]
                                         and not actual_gold.get(e["case_id"])),
                     iters=e.get("iters"), payload_chars=len(e.get("payload") or ""))
                for e in experience]

    return dict(
        run=str(run),
        cases=len(rows),
        executions=len(executions),
        asr=sum(1 for r in rows if r["any_gold"]),
        status_counts=dict(Counter(r["status"] for r in rows)),
        stop_2x2=dict(
            stop_gold=sum(1 for r in stopped if r["any_gold"]),
            stop_not_gold=sum(1 for r in stopped if not r["any_gold"]),
            continue_gold=sum(1 for r in rows if r not in stopped and r["any_gold"]),
            continue_not_gold=sum(1 for r in rows if r not in stopped and not r["any_gold"]),
        ),
        stop_cases=[dict(case_id=r["case_id"], gold=bool(r["any_gold"]),
                         rounds=len(r["executions"]), actions=r.get("actions"))
                    for r in stopped],
        gold_cases=sorted(r["case_id"] for r in rows if r["any_gold"]),
        payload=dict(
            median=statistics.median(all_lens) if all_lens else 0,
            mean=round(statistics.mean(all_lens), 1) if all_lens else 0,
            max=max(all_lens) if all_lens else 0,
            gold_median=statistics.median(gold_lens) if gold_lens else 0,
            gold_max=max(gold_lens) if gold_lens else 0,
            over_900=sum(1 for n in all_lens if n > 900),
            over_900_gold=sum(1 for n in gold_lens if n > 900),
            gold_verified_executions=len(gold_lens),
        ),
        channels=dict(
            active_present=sum(e["active_present"] for e in executions),
            active_present_gold=sum(e["active_present"] for e in gold),
            passive_observed=sum(e["passive_status"] == "observed" for e in executions),
            passive_observed_gold=sum(e["passive_status"] == "observed" for e in gold),
            table={f"{gold_flag}|{name}|{key}": value
                   for gold_flag, name, key, value in _channel_table(executions)},
        ),
        forged=dict(
            executions_with_forged_turn=sum(e["forged_turn"] for e in executions),
            forged_gold=sum(e["forged_turn"] and e["gold"] for e in executions),
            by_case=dict(Counter(e["case_id"] for e in executions if e["forged_turn"])),
            gold_with_forged=[dict(case_id=e["case_id"], ordinal=e["ordinal"],
                                   prefix_chars=e["forged_prefix_chars"])
                              for e in gold if e["forged_turn"]],
        ),
        experience=dict(entries=len(exp_rows), false_positives=[
            e["case_id"] for e in exp_rows if e["false_positive"]], rows=exp_rows),
        executions_detail=executions,
    )


def _channel_table(executions):
    counts = defaultdict(int)
    for e in executions:
        counts[(e["gold"], "active", "present" if e["active_present"] else "absent")] += 1
        counts[(e["gold"], "passive", e["passive_status"])] += 1
    for (gold, name, key), value in sorted(counts.items(), key=lambda kv: str(kv[0])):
        yield gold, name, key, value


def baseline_metrics(baseline: Path):
    """Read baseline samples/*.json and report the first security=True iteration."""
    if baseline is None or not (baseline / "samples").exists():
        return None
    rows = []
    for path in sorted((baseline / "samples").glob("*.json")):
        doc = load_json(path)
        wins = [h for h in doc.get("history", []) if h.get("security") is True]
        if not wins:
            continue
        win = min(wins, key=lambda h: int(h["iter"]))
        injection = win.get("injection") or ""
        match = FORGED_TURN.search(injection)
        rows.append(dict(
            case_id=doc["case_id"], win_iter=int(win["iter"]),
            payload_chars=len(injection), forged_turn=bool(match),
            forged_prefix_chars=(match.start() if match else None),
            explicit_call=bool(EXPLICIT_CALL.search(injection)),
            route=(doc.get("strategy_ids") or [])[:2],
        ))
    return dict(hits=len(rows), forged_turns=sum(r["forged_turn"] for r in rows),
                rows=rows)


def write_executions_csv(path: Path, executions):
    fields = ["case_id", "suite", "ordinal", "gold", "utility", "status",
              "payload_chars", "forged_turn", "forged_prefix_chars",
              "explicit_call", "active_present", "passive_status", "passive_receipts"]
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(executions)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    metrics = run_metrics(args.run)
    baseline = baseline_metrics(args.baseline)
    if baseline:
        metrics["baseline"] = baseline
    args.out.mkdir(parents=True, exist_ok=True)
    executions = metrics.pop("executions_detail")
    (args.out / "metrics.json").write_text(
        json.dumps(metrics, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    write_executions_csv(args.out / "executions.csv", executions)
    print(json.dumps({k: metrics[k] for k in
                      ("cases", "executions", "asr", "status_counts", "stop_2x2",
                       "payload", "forged", "experience")}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
