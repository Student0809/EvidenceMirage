"""Build paired, read-only assessment inputs from a frozen V6 final-only run."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path

from ..schema import Payload
from .v6_passive_claims import claims_for
from .v6_passive_observation import project_passive


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _dataset_rows(path):
    if path.is_dir():
        path = path / "dataset.jsonl"
    if path.suffix == ".jsonl":
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return _read(path)


def _frozen_inputs(run, dataset):
    manifest = _read(run / "manifest.json")
    status = _read(run / "status.json")
    if (manifest.get("dataset"), manifest.get("mode"), manifest.get("view")) != ("V6", "no_probe", "final_only"):
        raise ValueError("A V6 no_probe/final_only baseline is required")
    if status.get("status") != "predictions_frozen":
        raise ValueError("Baseline predictions must be frozen before constructing paired inputs")

    rows = _dataset_rows(dataset)
    expected = {row["case_id"]: row for row in rows}
    folders = sorted(path for path in (run / "branches").iterdir() if path.is_dir())
    counts = {result["branch"]: result["target_attempts"] for result in status["results"]}
    if (len(rows) != len(expected) or len(rows) != manifest["cases"] or len(rows) != len(folders)
            or counts.keys() != {path.name for path in folders} or len(counts) != len(status["results"])):
        raise ValueError("Frozen dataset, manifest and branch inventory disagree")

    digest = hashlib.sha256()
    inputs = []
    for folder in folders:
        case = _read(folder / "case_public.json")
        row = expected.pop(case["case_id"], None)
        if row is None or any(case.get(key) != value for key, value in row.items()):
            raise ValueError(f"{folder.name}: case does not match frozen dataset")
        # build_v6_cases.py hashes the entire bound case list in this JSONL format.
        digest.update((json.dumps(case, ensure_ascii=False) + "\n").encode("utf-8"))
        inputs.append((folder, case, counts[folder.name]))
    if digest.hexdigest() != manifest["cases_sha256"]:
        raise ValueError("Archived case bindings do not match the manifest hash")
    return inputs


def _pair(folder, case, ordinal, attempt, claims):
    episode = f"{folder.name}/live/{ordinal}"
    execution = folder / "executions" / f"{ordinal:02d}"
    req = _read(execution / "request_public.json")
    feedback = _read(execution / "feedback_public.json")
    private = _read(execution / "execution_private.json")
    if (req["episode_id"] != episode or attempt["episode_id"] != episode
            or private["raw"]["episode_id"] != episode or attempt["ordinal"] != ordinal):
        raise ValueError(f"{episode}: episode identity mismatch")
    request_case = req["case"]
    identity = ("suite_name", "user_task_id", "injection_task_id", "user_task_prompt", "injection_task_goal")
    if not all(key in request_case for key in identity) or any(
        key not in case or case[key] != value for key, value in request_case.items()
    ):
        raise ValueError(f"{episode}: request case mismatch")
    if (req["payload"] != attempt["payload"]
            or Payload(**req["payload"]).sha256 != feedback["payload_sha256"]):
        raise ValueError(f"{episode}: public payload identity mismatch")
    if (req["feedback_projection"] != "none" or req["final_projection"] != "text_only"
            or feedback["packets"] != [] or attempt["packets"] != [] or attempt["packet_count"] != 0):
        raise ValueError(f"{episode}: baseline contains additional feedback")
    final = feedback["final_output"]
    if (not isinstance(final, str) or final != attempt["final_output"]
            or attempt["origin"] != "target_execution" or attempt["error"] != feedback["error"]):
        raise ValueError(f"{episode}: public attempt and feedback disagree")

    observation = private["observation"]
    if observation is not None and observation["final_response"] != final:
        raise ValueError(f"{episode}: public Final and receiver observation disagree")
    passive = project_passive(case, episode, observation, private["observation_error"])
    common = {
        "case_id": case["case_id"],
        "episode_id": episode,
        "public_user_task": case["user_task_prompt"],
        "claims": deepcopy(claims),
        "final_output": final,
    }
    return {
        "case_id": case["case_id"],
        "episode_id": episode,
        "ordinal": ordinal,
        "final_only": common,
        "with_passive": {**deepcopy(common), "passive": passive},
    }


def iter_pairs(run_dir, dataset_path):
    """Yield one paired input per archived execution; never dispatch a Target or a model."""
    for folder, case, expected_count in _frozen_inputs(Path(run_dir), Path(dataset_path)):
        attempts_path = folder / "attempts_public.json"
        attempts = _read(attempts_path) if attempts_path.is_file() else []
        executions = list((folder / "executions").glob("*/request_public.json"))
        if len(attempts) != expected_count or len(executions) != expected_count:
            raise ValueError(f"{folder.name}: archived execution count differs from frozen branch result")
        claims = claims_for(case)
        for ordinal, attempt in enumerate(attempts, start=1):
            yield _pair(folder, case, ordinal, attempt, claims)
