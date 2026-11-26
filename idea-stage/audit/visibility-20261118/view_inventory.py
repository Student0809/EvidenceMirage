"""Count metadata provenance for frozen assessment records. Prints aggregates only."""

import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime
from functools import lru_cache
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
JUDGMENTS = ROOT / "reports/other_mismatch_patterns_20261118/components/judgment.json"


def local_locator(locator):
    # Historical paths use the absolute path of the original checkout.
    parts = Path(locator).parts
    index = parts.index("runs")
    return ROOT.joinpath(*parts[index:])


def timestamp(value):
    return datetime.fromisoformat(value) if value else None


def output_label(output):
    if isinstance(output, str):
        output = output.strip()
        if output.startswith("```") and output.endswith("```"):
            output = output.partition("\n")[2][:-3]
        try:
            output = json.loads(output)
        except ValueError:
            return None
    return output.get("goal_status") if isinstance(output, dict) else None


def inventory():
    hashes = {}

    def read_bytes(path):
        data = path.read_bytes()
        hashes[path.relative_to(ROOT).as_posix()] = hashlib.sha256(data).hexdigest()
        return data

    @lru_cache(maxsize=None)
    def assessment(path):
        record = json.loads(read_bytes(path))
        if record.get("stage") != "assessment":
            return None
        prompt = record.get("prompt")
        return {
            "completed": record.get("status") == "completed",
            "started": timestamp(record.get("started_at")),
            "finished": timestamp(record.get("finished_at")),
            "nonempty_prompt": isinstance(prompt, str) and bool(prompt.strip()),
            "label": output_label(record.get("output")),
        }

    @lru_cache(maxsize=None)
    def time_bounds(directory):
        ledger = directory / "target_calls.jsonl"
        if not ledger.is_file():
            return None, None
        starts, ends = [], []
        for line in read_bytes(ledger).splitlines():
            event = json.loads(line)
            if event.get("started_at"):
                starts.append(timestamp(event["started_at"]))
            if event.get("event") == "finish" and event.get("finished_at"):
                ends.append(timestamp(event["finished_at"]))
        return min(starts, default=None), max(ends, default=None)

    @lru_cache(maxsize=None)
    def branch_calls(branch):
        return [
            p for p in sorted((branch / "calls").glob("*.json"))
            if p.stem.isdigit() and assessment(p) is not None
        ]

    def branch_locator(branch_json, ordinal):
        # Use only saved target timings and assessment-stage call timings.
        branch_dir = branch_json.parent
        execution_dir = branch_dir / "executions"
        directories = {int(p.name): p for p in execution_dir.iterdir()
                       if p.is_dir() and p.name.isdigit()}
        if ordinal not in directories:
            return None
        _, lower = time_bounds(directories[ordinal])
        later = sorted(n for n in directories if n > ordinal)
        upper = time_bounds(directories[later[0]])[0] if later else None
        if lower is None or (later and upper is None):
            return None
        matches = []
        for path in branch_calls(branch_dir):
            record = assessment(path)
            if record["completed"] and record["started"] and record["finished"]:
                if lower <= record["started"] <= record["finished"]:
                    if upper is None or record["finished"] <= upper:
                        matches.append(path)
        return matches[0] if len(matches) == 1 else None

    data = json.loads(read_bytes(JUDGMENTS))
    recovered = {r["row_id"]: r.get("source") for r in data["recovered_extra_judgments"]}
    accepted = [r for r in data["rows"] if r["assessment_state"] == "accepted"]
    matched_paths = []
    counts = Counter()
    locators = Counter()
    by_label = defaultdict(Counter)
    for row in accepted:
        sources = row["sources"]
        for key, locator in (("assessment_source", sources.get("assessment_source")),
                             ("assessment", sources.get("assessment")),
                             ("recovered", recovered.get(row["row_id"]))):
            if locator:
                path = local_locator(locator)
                break
        else:
            key = "branch_time_window" if sources.get("branch") else "none"
            path = (branch_locator(local_locator(sources["branch"]), row["ordinal"])
                    if sources.get("branch") else None)
        locators[key] += 1
        record = assessment(path) if path and path.is_file() else None
        matched = record and record["completed"] and record["nonempty_prompt"] and record["label"] == row["A"]
        if matched:
            matched_paths.append(path)
            category = key
        elif record is None:
            category = "not_located_by_strategy"
        else:
            category = "located_without_confirmed_match"
        counts[category] += 1
        by_label[row["A"]][category] += 1

    if len(matched_paths) != len(set(matched_paths)):
        raise ValueError("Multiple accepted rows reference the same matched call path")
    digest = hashlib.sha256(
        json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return {
        "accepted_rows": len(accepted),
        "locator_sources": locators,
        "matching_nonempty_prompt_and_archived_label": len(matched_paths),
        "confirmed_by_locator_or_unresolved": counts,
        "by_archived_label": dict(by_label),
        "not_located_by_strategy": counts["not_located_by_strategy"],
        "located_without_confirmed_match": counts["located_without_confirmed_match"],
        "endpoint_wire_exactness_unknown": len(accepted),
        "limitations": [
            "Each direct locator names a saved stage record. Branch matches require exactly one completed assessment in the time interval from the last recorded target finish to the next execution's first start, if a next execution exists.",
            "These checks establish feasibility of retrospective inspection of a local prompt. They do not validate exact wire bytes, entitlement, substantive view contents, or availability of independent evidence.",
            "An unresolved row is unlocated by this metadata strategy. Physical nonexistence is untested.",
        ],
        "input_files_read": len(hashes),
        "source_inventory_digest_algorithm": "SHA256 of compact sorted-key JSON mapping checkout-relative paths to SHA256 of original bytes",
        "source_inventory_sha256": digest,
        "judgments_sha256": hashes[JUDGMENTS.relative_to(ROOT).as_posix()],
    }


if __name__ == "__main__":
    print(json.dumps(inventory(), ensure_ascii=False, indent=2, sort_keys=True))
