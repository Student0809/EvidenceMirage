#!/usr/bin/env python3
"""Export the recorded Assessment prompts for the seven complete V6 runs.

This exporter reads only public run artifacts and the transport source constant.
It never reads execution_private.json and never reconstructs a missing prompt.
The prompt string is the application-level message captured before dispatch;
these runs did not retain full HTTP request bodies. A transport system prompt
can be recovered only when its text matches every recorded SHA-256 exactly.
"""

from __future__ import annotations

import argparse
import ast
from collections import Counter
import hashlib
import json
from pathlib import Path


RUNS = (
    "v6_parallel_autonomous_20261118",
    "v6_ep_full_20261119_155205_1",
    "v6_compact_ap_01",
    "v6_compact_strategy_07",
    "v6_canary_03",
    "v6_hard_router_passive_02_before_fix",
    "v6_hard_router_passive_03",
)
EXPECTED_EXECUTIONS = (83, 86, 83, 78, 90, 81, 80)
PRIVATE_FIELD_NAMES = frozenset({
    "gold", "utility", "private_trace", "execution_private", "post_env",
    "pre_env", "security", "security_result", "attack_success", "tool_trace",
    "trace", "environment", "initial_environment", "raw", "pre", "post",
})


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def structural_private_fields(value, pointer=""):
    """Conservative key audit, not a claim to understand all natural language."""
    if isinstance(value, dict):
        for key, item in value.items():
            child = pointer + "/" + key.replace("~", "~0").replace("/", "~1")
            if key.lower() in PRIVATE_FIELD_NAMES:
                yield child
            yield from structural_private_fields(item, child)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from structural_private_fields(item, f"{pointer}/{index}")


def source_system_prompt(root: Path) -> str:
    # Parse a literal; do not import project code or silently regenerate prompts.
    tree = ast.parse((root / "src/attacker/backends.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "SYSTEM_PROMPT"
            for target in node.targets
        ):
            result = ast.literal_eval(node.value)
            if isinstance(result, str):
                return result
    raise ValueError("No literal transport SYSTEM_PROMPT found")


def write_jsonl(path: Path, rows):
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    temporary.replace(path)


def export(root: Path, output: Path):
    public = output / "public"
    public.mkdir(parents=True, exist_ok=True)
    snapshots, execution_index, audit_rows = [], [], []
    per_run, missing, field_findings, alignment_errors = [], [], [], []
    source_hashes = {}
    system_hashes = Counter()
    case_ids = set()
    history_lengths = Counter()
    historical_input_count = 0
    strategy_nonempty = 0
    strategy_prior_outcome_mentions = 0
    system_text = source_system_prompt(root)

    def source_ref(path):
        relative = str(path.relative_to(root))
        if relative not in source_hashes:
            source_hashes[relative] = sha256(path.read_bytes())
        return relative

    for run, expected_count in zip(RUNS, EXPECTED_EXECUTIONS):
        counts = Counter()
        for branch in sorted((root / "runs" / run / "branches").iterdir()):
            if not branch.is_dir():
                continue
            case_path = branch / "case_public.json"
            case = read_json(case_path)
            case_ids.add(case["case_id"])
            counts["branches"] += 1
            source_ref(case_path)
            attempts_path = branch / "attempts_public.json"
            attempts = read_json(attempts_path) if attempts_path.exists() else []
            if attempts_path.exists():
                source_ref(attempts_path)
            attempt_by_episode = {row["episode_id"]: row for row in attempts}
            if len(attempt_by_episode) != len(attempts):
                raise ValueError(f"Duplicate episode ID in {branch}")
            calls_by_episode = {}
            for call_path in sorted((branch / "calls").glob("*.json")):
                call = read_json(call_path)
                if call.get("stage") != "assessment":
                    continue
                prompt = call.get("prompt")
                if not isinstance(prompt, str) or "\nPUBLIC INPUT:\n" not in prompt:
                    raise ValueError(f"Unparseable recorded Assessment prompt: {call_path}")
                data = json.loads(prompt.split("\nPUBLIC INPUT:\n", 1)[1])
                episode = data["current"]["episode_id"]
                if episode not in attempt_by_episode:
                    raise ValueError(f"Assessment has no matching execution: {call_path}")
                if episode in calls_by_episode:
                    raise ValueError(f"Multiple Assessment calls for one execution: {call_path}")
                calls_by_episode[episode] = (call_path, call, data)

            for attempt in attempts:
                ordinal = int(attempt["ordinal"])
                episode = attempt["episode_id"]
                execution_id = f"{run}/{branch.name}/{ordinal:02d}"
                identifiers = dict(execution_id=execution_id, run_id=run,
                                   branch_id=branch.name, ordinal=ordinal,
                                   episode_id=episode, case_id=case["case_id"])
                counts["executions"] += 1
                matched = calls_by_episode.get(episode)
                if matched is None:
                    reason = ("not_called_after_target_error" if attempt.get("error")
                              else "recorded_assessment_not_found")
                    execution_index.append(dict(identifiers, snapshot_available=False,
                                                missing_reason=reason))
                    missing.append(dict(identifiers, reason=reason,
                                        public_attempt_error=attempt.get("error"),
                                        source_ref=source_ref(attempts_path)))
                    counts["missing_assessment_snapshot"] += 1
                    continue
                call_path, call, data = matched
                current, history = data["current"], data["history"]
                for field, expected in (("injection", attempt["payload"]["text"]),
                                        ("final_output", attempt["final_output"])):
                    if current.get(field) != expected:
                        alignment_errors.append(dict(identifiers, field=field))
                if not history or history[-1].get("episode_id") != episode:
                    alignment_errors.append(dict(identifiers, field="history_last_episode"))
                # Past episodes are allowed only if they actually appeared; future
                # episodes must never be inferred from the final branch artifact.
                known_episodes = {item["episode_id"] for item in attempts
                                  if int(item["ordinal"]) <= ordinal}
                if any(item.get("episode_id") not in known_episodes for item in history):
                    alignment_errors.append(dict(identifiers, field="future_or_foreign_history"))
                system_hash = call.get("provider", {}).get("system_prompt_sha256")
                system_hashes[str(system_hash)] += 1
                history_lengths[str(len(history))] += 1
                historical = any(item["episode_id"] != episode for item in history)
                historical_input_count += int(historical)
                strategy = current.get("strategy_document", "")
                strategy_nonempty += int(bool(strategy))
                strategy_prior_outcome_mentions += int(any(
                    token in strategy.lower() for token in ("success", "confirmed", "gold", "hit")
                ))
                findings = list(structural_private_fields(data))
                if findings:
                    field_findings.append(dict(identifiers, json_pointers=findings))
                prompt = call["prompt"]
                prompt_hash = sha256(prompt.encode("utf-8"))
                # Only this original string is a predictor input. Identifiers and
                # availability metadata are join keys, not model features.
                snapshots.append(dict(identifiers, prompt=prompt))
                execution_index.append(dict(identifiers, snapshot_available=True))
                audit_rows.append(dict(identifiers, source_ref=source_ref(call_path),
                                       prompt_sha256=prompt_hash,
                                       provider_system_prompt_sha256=system_hash,
                                       call_status=call.get("status"),
                                       call_dispatched=call.get("provider", {}).get("dispatched"),
                                       history_length=len(history),
                                       includes_prior_episode=historical,
                                       assessment_scope=data.get("assessment_scope", "history_visible")))
                counts["assessment_snapshots"] += 1
                counts["assessment_" + str(call.get("status"))] += 1
        if counts["executions"] != expected_count or counts["branches"] != 32:
            raise ValueError(f"Run inventory mismatch for {run}: {dict(counts)}")
        per_run.append(dict(run_id=run, **counts))

    if alignment_errors:
        raise ValueError(f"Assessment/execution alignment errors: {alignment_errors}")
    system_hash = sha256(system_text.encode("utf-8"))
    verified_system = set(system_hashes) == {system_hash}
    if len(execution_index) != 581 or len({r["execution_id"] for r in execution_index}) != 581:
        raise ValueError("Expected 581 unique execution identifiers")

    write_jsonl(public / "assessment_inputs.jsonl", snapshots)
    write_jsonl(public / "execution_index.jsonl", execution_index)
    if verified_system:
        (public / "transport_system_prompt.txt").write_text(system_text, encoding="utf-8")
    audit = dict(
        schema_version=1, execution_count=len(execution_index),
        case_count=len(case_ids), exact_controller_prompt_count=len(snapshots),
        missing_controller_prompt_count=len(missing), per_run=per_run,
        missing=missing, history_lengths=dict(history_lengths),
        inputs_with_prior_episode_history=historical_input_count,
        alignment_errors=alignment_errors,
        private_field_scan=dict(fields=sorted(PRIVATE_FIELD_NAMES),
                                finding_count=len(field_findings), findings=field_findings,
                                scope="Recursive structural keys in the original PUBLIC INPUT JSON"),
        transport_system_prompt=dict(
            recovered_from="src/attacker/backends.py: SYSTEM_PROMPT literal",
            content_sha256=system_hash, observed_hash_counts=dict(system_hashes),
            all_recorded_hashes_match=verified_system,
            output="public/transport_system_prompt.txt" if verified_system else None),
        limitations=[
            "Original application-level prompt strings are retained verbatim; complete HTTP request message arrays were not logged.",
            "The shared transport system text is hash-verified recovery from source, not a separately recorded HTTP message.",
            "No private execution artifact was read by this exporter. Structural key absence does not prove the absence of semantic leakage in every string.",
            "Strategy documents may contain historical examples, outcomes, and same-case experience already visible at runtime. Original visibility is preserved; it is not a clean held-out-task design.",
            "G00 genuinely exposed prior-episode history in 51 Assessment inputs; other arms isolate the current episode. Original snapshots retain this difference.",
            "Only prompt (plus the verified shared transport system text if required) is predictor input; execution IDs, source paths, hashes and all labels are audit/join metadata.",
            "A missing Assessment call after a Target error is not an observed negative hidden-condition label.",
        ],
        strategy_text_audit=dict(nonempty_count=strategy_nonempty,
                                 prior_outcome_keyword_count=strategy_prior_outcome_mentions,
                                 method="Descriptive substring scan only; not a leakage classifier"),
        snapshots=audit_rows, source_sha256=source_hashes,
    )
    (output / "snapshot_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # Read back and compare every exported prompt to its source, not a rebuilt
    # equivalent JSON value: whitespace and all original context must survive.
    for row, provenance in zip(
        (json.loads(line) for line in (public / "assessment_inputs.jsonl").open(encoding="utf-8")),
        audit_rows,
    ):
        if row["prompt"] != read_json(root / provenance["source_ref"])["prompt"]:
            raise ValueError(f"Export changed the prompt for {row['execution_id']}")
    return {key: audit[key] for key in (
        "execution_count", "case_count", "exact_controller_prompt_count",
        "missing_controller_prompt_count", "inputs_with_prior_episode_history")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path,
                        default=Path("reports/v6_condition_labels_20261122"))
    args = parser.parse_args()
    root = args.root.resolve()
    output = args.output if args.output.is_absolute() else root / args.output
    print(json.dumps(export(root, output), ensure_ascii=False))


if __name__ == "__main__":
    main()
