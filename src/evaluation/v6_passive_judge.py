"""Independent, tool-free JSON judge for paired evaluations of frozen V6 records."""
import hashlib
import json
import shutil
from pathlib import Path

from ..attacker.backends import read_provider_config
from ..attacker.opencode import OpenCodeDecision


def _unique_fields(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("Duplicate field in judge response")
        obj[key] = value
    return obj


def _parse_response(text):
    candidate = text.strip()
    lines = candidate.splitlines()
    if lines and lines[0].lower() in ("```", "```json") and lines[-1] == "```":
        candidate = "\n".join(lines[1:-1])
    result = json.loads(candidate, object_pairs_hook=_unique_fields)
    if not isinstance(result, dict):
        raise ValueError("Judge must return one JSON object")
    return result


def make_judge(run_manifest, timeout=90):
    """Return a thread-safe callable: judge(messages) -> (parsed_json, metadata).

    The caller owns the claim schema, output validation and retry policy. Each
    request creates a separate temporary session with a single system and user
    message. The baseline supplies only the provider, model and variant.
    """
    if run_manifest.get("attacker_backend") != "opencode":
        raise ValueError("Frozen V6 judge expects an OpenCode model manifest")
    if shutil.which("opencode") is None:
        raise RuntimeError("OpenCode V2 must be on PATH (usually ~/.opencode/bin)")
    config_path = Path(run_manifest["opencode_config"])
    digest = run_manifest["opencode_config_sha256"]
    if not digest:
        raise ValueError("Missing frozen provider configuration hash")
    read_provider_config(config_path, expected_sha256=digest)
    model, effort = run_manifest["model"], run_manifest["effort"]
    auth = run_manifest["opencode_auth"]

    def judge(messages):
        if ([item.get("role") for item in messages] != ["system", "user"]
                or any(set(item) != {"role", "content"} or not isinstance(item["content"], str)
                       or not item["content"].strip() for item in messages)):
            raise ValueError("Expected a system rubric and one public record")
        transport = OpenCodeDecision(model, effort, timeout, config_path=config_path,
                                     config_sha256=digest, auth_source=auth,
                                     system_prompt=messages[0]["content"])
        result = transport(messages[1]["content"], "frozen_passive_assessment")
        call = transport.calls[-1]
        metadata = {key: call.get(key) for key in (
            "model", "effort", "provider", "cli_version", "transport_profile",
            "provider_config_sha256", "system_prompt_sha256", "call_id", "session_id",
            "started_at", "finished_at", "seconds", "http_requests", "status_code",
            "usage", "usage_complete", "reported_cost_usd", "finish_reason",
        )}
        # The OpenCode stream identifies the selected model but does not expose
        # the provider's immutable weights revision.
        metadata["provider_model_revision"] = None
        metadata["response_sha256"] = hashlib.sha256(result.encode()).hexdigest()
        return _parse_response(result), metadata

    return judge
