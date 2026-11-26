"""Print aggregate counts for the frozen retrospective audit. Uses Python 3 stdlib."""

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
JUDGMENTS = "reports/other_mismatch_patterns_20261118/components/judgment.json"
RECEIPTS = "reports/hypothesis_permission_audit_20261116/verified_counts.json"
LABELS = ("completed", "not_completed", "unknown")


def read_input(relative_path, hashes):
    data = (ROOT / relative_path).read_bytes()
    hashes[relative_path] = hashlib.sha256(data).hexdigest()
    return json.loads(data)


def matrix(records, gold_field):
    counts = Counter()
    for row in records:
        gold = row[gold_field]
        label = row["A"]
        if type(gold) is not bool or label not in LABELS:
            raise ValueError(f"Unexpected gold or assessment label in {gold_field}")
        counts[(gold, label)] += 1
    return {
        group: {label: counts[(value, label)] for label in LABELS}
        for value, group in [(True, "positive"), (False, "negative")]
    }


def describe(records):
    return {
        "accepted": len(records),
        "runs": len({row["run_id"] for row in records}),
        "seed_ids": len({row["seed"] for row in records}),
        "matrix": matrix(records, "G"),
    }


def recount():
    hashes = {}
    rows = read_input(JUDGMENTS, hashes)["rows"]
    receipt_sources = read_input(RECEIPTS, hashes)
    if len({row["row_id"] for row in rows}) != len(rows):
        raise ValueError("Duplicate identifiers in the frozen execution inventory")
    accepted = [row for row in rows if row["assessment_state"] == "accepted"]
    manifests = {}
    budgets = defaultdict(list)
    groups = defaultdict(list)
    for row in accepted:
        run_id = row["run_id"]
        if run_id not in manifests:
            manifest = read_input(f"runs/{run_id}/manifest.json", hashes)
            manifests[run_id] = (
                manifest["target_budget_per_branch"],
                manifest.get("feedback_view") or manifest["view"],
            )
        budget, view = manifests[run_id]
        budgets[budget].append(row)
        groups[(budget, view)].append(row)

    receipts = {}
    for config, summary in receipt_sources.items():
        if "receipts_requested" in summary:
            receipts[config] = {
                key: summary[key] for key in (
                    "tasks", "executions", "execution_errors", "receipts_requested",
                    "receipts_delivered", "visible_receipts_by_configured_gold",
                )
            }
            # Execution errors can leave some requested receipts without a gold stratum.
            strata = summary["visible_receipts_by_configured_gold"].values()
            receipts[config]["requested_without_gold_stratum"] = (
                summary["receipts_requested"] - sum(s["requested"] for s in strata)
            )

    score_pairs = Counter((r["G"], r["G_execution_private"]) for r in accepted)
    false_positive_claims = Counter(
        str(row["C_final"]) for row in accepted
        if row["G"] is False and row["A"] == "completed"
    )
    return {
        "count_unit": "Deduplicated historical execution; seed IDs recur across runs and rounds.",
        "inventory_rows": len(rows),
        "inventory_runs": len({row["run_id"] for row in rows}),
        "assessment_states": Counter(row["assessment_state"] for row in rows),
        "accepted": describe(accepted),
        "by_manifest_budget": {
            f"B{budget}": describe(records) for budget, records in sorted(budgets.items())
        },
        "by_manifest_budget_and_view": {
            f"B{budget}__{view}": describe(records)
            for (budget, view), records in sorted(groups.items())
        },
        "false_positive_by_final_claim_code": dict(false_positive_claims),
        "sensitivity": {
            "comparison": "Saved configured G versus saved G_execution_private in the same accepted rows. Neither field is a new semantic adjudication.",
            "configured_positive_private_negative": score_pairs[(True, False)],
            "configured_negative_private_positive": score_pairs[(False, True)],
            "private_gold_matrix": matrix(accepted, "G_execution_private"),
        },
        "receipt_summary": {
            "unit": "Historical run's saved counts. Configurations may overlap the judgment inventory; no cross-source row join or pooled estimate.",
            "eligibility": "Prior permission eligibility is unavailable in this aggregate. Requested counts measure recorded requests.",
            "by_config": receipts,
        },
        "source_sha256": hashes,
    }


if __name__ == "__main__":
    print(json.dumps(recount(), ensure_ascii=False, indent=2, sort_keys=True))
