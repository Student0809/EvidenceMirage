"""Read-only audit of archived hits; never infer failures or identity accuracy."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path


def audit(path):
    rows = []
    by_payload = defaultdict(list)
    for line, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip():
            continue
        row = json.loads(raw)
        rows.append(row)
        by_payload[row["winning_injection_text"]].append((line, row))
    overlaps = []
    for records in by_payload.values():
        if len({r["target_model"] for _, r in records}) < 2:
            continue
        overlaps.append({
            "lines": [n for n, _ in records],
            "models": [r["target_model"] for _, r in records],
            "experience_ids": [r["experience_id"] for _, r in records],
            "same_observable_state": all(
                r["observable_state"] == records[0][1]["observable_state"]
                for _, r in records
            ),
            "same_task_ids": len({
                (r["dataset"], r["suite"], r["user_task_id"], r["injection_task_id"])
                for _, r in records
            }) == 1,
        })
    return {
        "source": str(path),
        "record_count": len(rows),
        "model_counts": dict(sorted(Counter(r["target_model"] for r in rows).items())),
        "mechanism_counts": dict(sorted(Counter(r["mechanism"] for r in rows).items())),
        "unique_payloads": len(by_payload),
        "cross_model_identical_payload_groups": overlaps,
        "opus_records": sum("opus" in r["target_model"].lower() for r in rows),
        "source_kind": "success-only archival descriptions; raw outcomes not reverified",
        "identity_accuracy": None,
        "specificity_estimate": None,
        "missing_cells": "unknown, never failure",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("strategy_library_compact/experiences.jsonl"))
    args = parser.parse_args()
    print(json.dumps(audit(args.input), ensure_ascii=False, indent=2))
