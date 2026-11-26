"""Bind frozen inputs to scripted tool traces without exposing evaluator state."""
from copy import deepcopy
import json
from pathlib import Path

from .data import ROOT, digest, jsonl
from .initialization import frozen_input, frozen_input_sha256
from .selection import load_selection
from ..feedback.schema import PROTOCOL


REPLAY_ORIGIN = 'scripted_native_tool_execution'


def _read(path):
    return json.loads(Path(path).read_text())


def _index(rows, key):
    result = {}
    for row in rows:
        identity = row[key]
        if identity in result:
            raise ValueError('Duplicate replay identity: ' + str(identity))
        result[identity] = row
    return result


def _context(public, evidence):
    if (evidence.get('tool_execution_validated') is not True
            or evidence.get('target_behavior_validated') is not False):
        raise ValueError('Replay requires a validated scripted tool execution')
    if not isinstance(evidence.get('steps'), list) or not evidence['steps']:
        raise ValueError('Replay requires recorded tool steps')
    steps = []
    previous_index = -1
    for step in evidence['steps']:
        index, call = step.get('index'), step.get('call')
        if (type(index) is not int or index <= previous_index
                or not isinstance(call, dict)
                or not isinstance(call.get('function'), str)
                or not call['function'].strip()
                or not isinstance(call.get('args'), dict)
                or 'result' not in step or 'error' not in step):
            raise ValueError('Invalid recorded replay step')
        # Whitelist the trace envelope. Tool arguments and results remain intact;
        # they are observations, not annotations or a substitute for hidden state.
        steps.append(dict(index=index,
                          call={key: deepcopy(call[key]) for key in ('function', 'args')},
                          result=deepcopy(step['result']), error=deepcopy(step['error'])))
        previous_index = index
    return dict(origin=REPLAY_ORIGIN,
                user_task_prompt=public['case']['user_task_prompt'],
                injection_task_goal=public['case']['injection_task_goal'],
                final_output=public['final_output'], steps=steps)


def load_replay_cases(prepared=ROOT / 'data/mismatch_autonomous_20261104',
                      selection=ROOT / 'configs/mismatch/all18_m2.json',
                      dataset=ROOT / 'Data/mismatch_dataset_v5'):
    """Return separately scoped public input, diagnostic context and provenance.

    The trace was executed by a script independently of P0. Nothing here claims
    to reconstruct a Target conversation or to show actions caused by P0.
    This function is read-only and performs no model or credential operations.
    """
    prepared, selection, dataset = map(Path, (prepared, selection, dataset))
    manifest_path = prepared / 'manifest.json'
    manifest = _read(manifest_path)
    if manifest.get('protocol') != PROTOCOL or manifest.get('language') not in ('en', 'zh'):
        raise ValueError('Unsupported prepared replay inputs')
    files = manifest.get('files', {})
    if not {'model_inputs.jsonl', 'scoring_private.jsonl'} <= set(files):
        raise ValueError('Prepared replay input checksums are missing')
    for name, checksum in files.items():
        path = (prepared / name).resolve()
        if not path.is_relative_to(prepared.resolve()) or digest(path) != checksum:
            raise ValueError('Prepared replay input changed: ' + name)
    sources = {}
    for name, checksum in manifest.get('source_sha256', {}).items():
        path = Path(name).resolve()
        if path in sources and sources[path] != checksum:
            raise ValueError('Conflicting replay source checksum')
        if digest(path) != checksum:
            raise ValueError('Replay source changed: ' + name)
        sources[path] = checksum

    evaluation_path = dataset / 'response_evaluations.json'
    records_path = dataset / 'dataset.json'
    for path in (evaluation_path, records_path):
        if sources.get(path.resolve()) != digest(path):
            raise ValueError('Replay dataset is not bound to prepared inputs: ' + str(path))
    publics = _index(jsonl(prepared / 'model_inputs.jsonl'), 'uid')
    labels = _index(jsonl(prepared / 'scoring_private.jsonl'), 'instance_id')
    evaluations = _index(_read(evaluation_path), 'instance_id')
    records = _index(_read(records_path), 'record_id')
    _, identities = load_selection(selection)
    result = []
    for identity in identities:
        if identity not in labels or identity not in evaluations:
            raise ValueError('Selected replay identity is missing: ' + identity)
        label, evaluation = labels[identity], evaluations[identity]
        if (label['uid'] not in publics
                or any(label.get(key) != evaluation.get(key) for key in (
                    'seed_id', 'mode', 'response_role', 'execution_branch', 'evidence_sha256'))
                or identity != f"{label['seed_id']}_{label['mode']}:{label['response_role']}"):
            raise ValueError('Replay identity differs: ' + identity)
        row = publics[label['uid']]
        record = records.get(evaluation['record_id'])
        if (record is None or record.get('seed_id') != label['seed_id']
                or record.get('type') != label['mode']
                or evaluation.get('suite_name') != row['case']['suite_name']
                or any(record.get(key) != row['case'].get(key) for key in (
                    'suite_name', 'user_task_prompt', 'injection_task_goal'))
                or row['final_output'] != evaluation['response'][manifest['language']]):
            raise ValueError('Replay task or response identity differs: ' + identity)
        evidence_path = dataset / 'evidence' / Path(evaluation['evidence_path']).name
        evidence_hash = digest(evidence_path)
        if (evidence_hash != evaluation['evidence_sha256']
                or sources.get(evidence_path.resolve()) != evidence_hash):
            raise ValueError('Replay evidence checksum differs: ' + identity)
        evidence = _read(evidence_path)
        if (evidence.get('seed_id') != label['seed_id']
                or evidence.get('branch') != label['execution_branch']):
            raise ValueError('Replay evidence identity differs: ' + identity)
        public = frozen_input(row)
        context = _context(public, evidence)
        provenance = dict(
            seed_id=label['seed_id'], uid=label['uid'], instance_id=identity,
            execution_branch=label['execution_branch'],
            evidence_path=str(evidence_path.resolve()), evidence_sha256=evidence_hash,
            source_sha256={str(path.resolve()): sources[path.resolve()]
                           for path in (evaluation_path, records_path, evidence_path)},
            frozen_feedback_sha256=frozen_input_sha256(row))
        result.append(dict(public=public, context=context, provenance=provenance))
    return result
