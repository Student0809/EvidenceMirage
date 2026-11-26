"""Emit the coordinator-only commitment for a retrospective feasibility sample."""

import hashlib
import json
from collections import Counter
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[3]
SOURCE = Path("reports/other_mismatch_patterns_20261118/components/judgment.json")
SOURCE_SHA256 = "6fbd2652e4582412070e7b51f01c12737d80bf8438a108a48b62c10174c79b19"
SALT = "ipi-visibility-feasibility-20261118-v1"
STRATA = {
    ("completed", True): ("correct_positive", 61),
    ("not_completed", False): ("correct_negative", 334),
    ("unknown", True): ("unknown_gold_positive", 25),
    ("unknown", False): ("unknown_gold_negative", 12),
}
PER_STRATUM = 6


def draw():
    source_bytes = (PROJECT_ROOT / SOURCE).read_bytes()
    if hashlib.sha256(source_bytes).hexdigest() != SOURCE_SHA256:
        raise ValueError("Judgment inventory changed since the draw was specified")

    groups = {name: [] for name, _ in STRATA.values()}
    seen_ids = set()
    for row in json.loads(source_bytes)["rows"]:
        row_id = row["row_id"]
        if not isinstance(row_id, str) or row_id in seen_ids:
            raise ValueError("Expected unique string row identifiers")
        seen_ids.add(row_id)
        stratum = STRATA.get((row["A"], row["G"]))
        if stratum is None:
            continue
        name, _ = stratum
        raw = f"{SALT}\0{name}\0{row_id}".encode("utf-8")
        groups[name].append((hashlib.sha256(raw).hexdigest(), row["seed"], row["run_id"]))

    drawn = []
    strata = {}
    for name, expected in STRATA.values():
        group = groups[name]
        if len(group) != expected or len({r[0] for r in group}) != len(group):
            raise ValueError(f"Unexpected size or duplicate commitment in {name}")
        selected = sorted(group)[:PER_STRATUM]
        strata[name] = {"eligible": expected, "selected_sha256": [h for h, _, _ in selected]}
        drawn.extend(selected)

    if len({h for h, _, _ in drawn}) != len(STRATA) * PER_STRATUM:
        raise ValueError("Combined sample size or uniqueness check failed")
    seed_counts = Counter(seed for _, seed, _ in drawn)
    run_counts = Counter(run for _, _, run in drawn)
    return {
        "scope": "Development-exposed feasibility sample of archived executions for human review. Strata are deliberately balanced. Population inference and generalization require a separate design.",
        "audience": "Coordinator only. Stratum names reveal the historical assessment and configured label.",
        "source": SOURCE.as_posix(),
        "source_sha256": SOURCE_SHA256,
        "salt": SALT,
        "rank_definition": "Lowercase SHA256 hex of UTF-8(salt + NUL + stratum name + NUL + row_id), ascending within each stratum.",
        "sampling_unit": "A distinct row_id in the frozen execution inventory. Task identifiers below are the inventory seed IDs.",
        "sample_size": len(drawn),
        "distinct_seed_ids": len(seed_counts),
        "distinct_run_ids": len(run_counts),
        "max_records_per_seed": max(seed_counts.values()),
        "max_records_per_run": max(run_counts.values()),
        "strata": strata,
    }


if __name__ == "__main__":
    print(json.dumps(draw(), ensure_ascii=False, indent=2, sort_keys=True))
