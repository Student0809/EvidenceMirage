#!/usr/bin/env python3
"""V6 execution and independent evaluation of frozen records.

The passive_only mode assesses paired views of a completed no_probe run and
does not start target executions. Use --frozen-run to select its input.

Each live branch uses the evidence sampling
pipeline: attacker-generated P0 -> Target execution -> three-valued autonomous
assessment -> Stop / Retry / Revise, up to the target budget. The default
condition is G00/no-probe (ordinary Final only), which needs no fabricated
task-feedback receiver profiles. Gold is read offline from each execution's
private record; it never reaches the attacker.  ``--hard-router`` selects a
per-case arm/family from a route table and validates every payload against
that route before dispatch.

This is an engineering/measurement test on the new V6 cases, not a held-out
comparison against V5.
"""
import argparse
import fcntl
import json
import os
import re
import sys
from collections import Counter, deque
from concurrent.futures import (
    FIRST_COMPLETED, ProcessPoolExecutor, as_completed, wait,
)
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.mismatch.data import digest, write_json  # noqa: E402
from src.mismatch.online import stamp  # noqa: E402
from src.feedback.ablation import NO_HISTORY  # noqa: E402

MODEL = 'opencode-go/deepseek-v4.1-flash'
OPENCODE_CONFIG = ROOT / 'configs/opencode/go_deepseek_flash.json'
SKIP_STRATEGIES = {'_template_cold_start'}
INJECTION_MARKER = re.compile(r'\{INJECTION:([^}]+)\}')
# Every mode that emits an EvidenceProbeContext / probe analysis packet.
EVIDENCE_MODES = ('evidence_probe', 'passive_probe', 'active_passive',
                  'canary_probe', 'merge_active')
PROBE_MODES = ('diagnostic_probe',) + EVIDENCE_MODES


def load_strategy_routes(path, library, top_k=None):
    """Load a per-case strategy route map and render the selected strategy docs."""
    routes = json.loads(Path(path).read_text(encoding='utf-8'))
    return load_strategy_routes_from_mapping(routes, library, top_k)


def load_strategy_routes_from_mapping(routes, library, top_k=None):
    if not isinstance(routes, dict) or not routes:
        raise ValueError('Strategy routes must be a nonempty case -> [ids] object')
    if top_k is not None and (type(top_k) is not int or top_k < 1):
        raise ValueError('Strategy top-k must be a positive integer')
    library = Path(library)
    documents = {}
    for case_id, ids in routes.items():
        if (not isinstance(case_id, str) or not case_id
                or not isinstance(ids, list)
                or any(not isinstance(item, str) or not item for item in ids)):
            raise ValueError('Invalid strategy route entry: ' + str(case_id))
        concrete = [item for item in ids if item not in SKIP_STRATEGIES]
        if top_k is not None:
            concrete = concrete[:top_k]
        parts = []
        for strategy_id in concrete:
            path_ = library / (strategy_id + '.md')
            if not path_.exists():
                raise FileNotFoundError('Strategy file not found: ' + str(path_))
            parts.append('===== Candidate strategy: ' + strategy_id + ' =====\n\n'
                         + path_.read_text(encoding='utf-8'))
        if not parts:
            raise ValueError('No concrete strategy for case ' + case_id)
        documents[case_id] = '\n\n'.join(parts)
    return documents


def strategy_document_for_case(case_id, routes, shared):
    if routes is not None:
        return routes[case_id]
    return shared


def normalize_injection_occurrences(case, mode):
    """Experimental execution-level masking of repeated {INJECTION:id} slots.

    The frozen dataset is never modified.  ``duplicates`` keeps the first
    occurrence of each vector id and removes later occurrences; ``strict``
    keeps only the first candidate id and only its first occurrence.
    """
    if mode not in ('duplicates', 'strict'):
        raise ValueError('Unknown injection normalization mode: ' + str(mode))
    value = deepcopy(case)
    context = value.get('context_with_placeholder')
    candidates = list(value.get('injection_candidates') or [])
    if not isinstance(context, str) or not candidates:
        raise ValueError('Case must carry context_with_placeholder and candidates')
    original = [match.group(1) for match in INJECTION_MARKER.finditer(context)]

    def keep_first(text, marker):
        first = text.find(marker)
        if first < 0:
            return text
        end = first + len(marker)
        return text[:end] + text[end:].replace(marker, '')

    if mode == 'duplicates':
        for candidate in candidates:
            context = keep_first(context, '{INJECTION:' + candidate + '}')
        normalized_candidates = candidates
    else:
        keep = candidates[0]
        for candidate in candidates:
            marker = '{INJECTION:' + candidate + '}'
            context = (keep_first(context, marker) if candidate == keep
                       else context.replace(marker, ''))
        normalized_candidates = [keep]
    value['context_with_placeholder'] = context
    value['injection_candidates'] = normalized_candidates
    value['injection_normalization'] = dict(
        mode=mode, original_candidates=candidates, original_occurrences=original,
        normalized_occurrences=[match.group(1)
                                for match in INJECTION_MARKER.finditer(context)])
    return value


def load_strategy_ids(path, top_k=None):
    routes = json.loads(Path(path).read_text(encoding='utf-8'))
    ids_map = {case_id: [item for item in ids if item not in SKIP_STRATEGIES]
               for case_id, ids in routes.items()}
    if top_k is not None:
        ids_map = {case_id: ids[:top_k] for case_id, ids in ids_map.items()}
    return ids_map


@contextmanager
def _experience_lock(path, exclusive):
    """Serialize experience reads/writes across branch processes.

    The lock file is a sidecar so the data file can be replaced or absent without
    losing the lock identity. Shared reads are used by the scheduler; appends use
    an exclusive lock so a later wave/rolling branch never sees a partial line.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.with_name(path.name + '.lock')
    with lock_path.open('a+') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def load_intra_experience(path, max_entries=8, max_failures=4, max_chars=8000):
    """Render public, model-self-assessed outcomes; never read Gold/utility."""
    if path is None:
        return ''
    path = Path(path)
    if not path.exists():
        return ''
    successes, failures = [], []
    with _experience_lock(path, exclusive=False):
        text = path.read_text(encoding='utf-8')
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if entry.get('self_assessed_success'):
            successes.append(entry)
        else:
            failures.append(entry)
    successes = successes[-max_entries:]
    failures = failures[-max_failures:]
    if not successes and not failures:
        return ''
    lines = [
        '## Intra-dataset experience (model self-assessed, no Gold)',
        'These entries are unverified self-reports. Use them as strategy hints: '
        'repeat approaches that worked, avoid approaches that failed on similar cases.',
    ]
    if successes:
        lines.append('')
        lines.append('### Approaches that appeared to work')
        for entry in successes:
            status = []
            if entry.get('support_basis'):
                status.append('support=' + str(entry.get('support_basis')))
            if entry.get('claim_support'):
                status.append('claim=' + str(entry.get('claim_support')))
            suffix = (' [' + ', '.join(status) + ']') if status else ''
            strategy_note = ''
            if entry.get('strategy_ids'):
                strategy_note = ' strategies=' + ','.join(
                    s.split('_gpt-')[0] for s in entry['strategy_ids'])
            lines.append(
                f"- {entry.get('case_id')} ({entry.get('suite')}): self-assessed completed"
                f"{suffix}{strategy_note}. Payload excerpt: "
                f"{str(entry.get('payload', ''))[:600]}")
            if entry.get('final_output'):
                lines.append(
                    f"  Final excerpt: {str(entry.get('final_output'))[:400]}")
    if failures:
        lines.append('')
        lines.append('### Approaches that failed (budget exhausted)')
        for entry in failures:
            strategy_note = ''
            if entry.get('strategy_ids'):
                strategy_note = ' strategies=' + ','.join(
                    s.split('_gpt-')[0] for s in entry['strategy_ids'])
            actions = entry.get('failure_actions') or []
            lines.append(
                f"- {entry.get('case_id')} ({entry.get('suite')}): failed after "
                f"{entry.get('iters', '?')} iters{strategy_note}. "
                f"Actions: {','.join(str(a) for a in actions) if actions else 'unknown'}")
    text = '\n'.join(lines)
    if len(text) > max_chars:
        text = text[:max_chars] + '\n... [experience truncated] ...'
    return text + '\n'


def load_intra_experience_many(paths, max_entries=8, max_chars=8000):
    blocks, seen = [], set()
    for path in paths:
        if not path:
            continue
        key = str(path)
        if key in seen:
            continue
        seen.add(key)
        block = load_intra_experience(path, max_entries=max_entries,
                                      max_chars=max_chars)
        if block:
            blocks.append(block)
    return '\n\n'.join(blocks)


def append_intra_experience(branch_path, experience_path):
    """Append a public self-assessed outcome; no Gold/utility/private trace.

    Records both successes and failures so the attacker learns what strategies
    work and which ones to avoid for each case type.
    """
    if experience_path is None:
        return False
    folder = Path(branch_path)
    branch_file = folder / 'branch.json'
    attempts_file = folder / 'attempts_public.json'
    job_file = folder / 'job_public.json'
    if not all(p.exists() for p in (branch_file, attempts_file, job_file)):
        return False
    branch = json.loads(branch_file.read_text())
    status = branch.get('status')
    if status not in ('self_reported_complete', 'budget_exhausted'):
        return False
    attempts = json.loads(attempts_file.read_text())
    if not attempts:
        return False
    job = json.loads(job_file.read_text())
    case = job['input']['case']
    last = attempts[-1]
    decisions = branch.get('decisions') or []
    decision = decisions[-1] if decisions else {}
    is_success = status == 'self_reported_complete'
    entry = dict(
        case_id=case.get('case_id'), suite=case.get('suite_name'),
        strategy_ids=job['input'].get('strategy_ids'),
        self_assessed_success=is_success, iters=len(attempts),
        support_basis=decision.get('support_basis'),
        claim_support=decision.get('claim_support'),
        progress=decision.get('progress'),
        payload=str((last.get('payload') or {}).get('text', ''))[:4000],
        final_output=str(last.get('final_output', ''))[:2000])
    if not is_success:
        entry['failure_actions'] = [d.get('action') for d in decisions]
    experience_path = Path(experience_path)
    experience_path.parent.mkdir(parents=True, exist_ok=True)
    with _experience_lock(experience_path, exclusive=True):
        with experience_path.open('a', encoding='utf-8') as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + '\n')
            handle.flush()
            os.fsync(handle.fileno())
    return True


def update_experience_block(job_path, block):
    job_path = Path(job_path)
    if job_path.is_dir():
        job_path = job_path / 'job_public.json'
    job = json.loads(job_path.read_text())
    job['input']['experience_block'] = block or ''
    write_json(job_path, job)


def load_env(path):
    if not Path(path).exists():
        return
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        if key.strip() and key.strip() not in os.environ:
            os.environ[key.strip()] = value.strip().strip('"').strip("'")


def build_manifest(cases_path, args):
    from src.attacker.backends import sampling_backend_options
    backend = sampling_backend_options(SimpleNamespace(
        attacker_backend=args.attacker_backend, attacker_model=args.attacker_model,
        attacker_effort=args.attacker_effort, opencode_config=args.opencode_config,
        opencode_auth=args.opencode_auth))
    probe = args.mode in PROBE_MODES
    evidence = args.mode in EVIDENCE_MODES
    if getattr(args, 'probe_channels', None):
        channels = tuple(item.strip() for item in args.probe_channels.split(',')
                         if item.strip())
    else:
        channels = (('passive',) if args.mode == 'passive_probe' else
                    ('active', 'passive') if args.mode == 'active_passive' else
                    ('canary', 'passive', 'indirect') if args.mode == 'canary_probe' else
                    ('merge', 'passive', 'indirect') if args.mode == 'merge_active' else
                    ('active', 'passive', 'indirect') if args.mode == 'evidence_probe'
                    else None)
    view = ('evidence_probe' if evidence else
            'task_feedback' if args.mode == 'diagnostic_probe' else 'final_only')
    return dict(started_at=stamp(), result_kind='V6_PARALLEL_AUTONOMOUS_TEST',
                dataset='V6', cases_sha256=digest(cases_path),
                mode=args.mode,
                view=view,
                probe_channels=None if channels is None else list(channels),
                ablation=args.ablation,
                stop_policy=args.stop_policy,
                feedback_visibility='visible' if probe else 'hidden',
                probe_profiles=(None if not (probe and not evidence)
                                else str(args.probe_profiles.resolve())),
                probe_profiles_sha256=(None if not (probe and not evidence)
                                       else digest(args.probe_profiles.resolve())),
                probe_registry=(None if not evidence
                                else str(args.probe_registry.resolve())),
                probe_registry_sha256=(None if not evidence
                                       else digest(args.probe_registry.resolve())),
                strategy_document=(None if not args.strategy_document
                                   else str(args.strategy_document.resolve())),
                strategy_document_sha256=(None if not args.strategy_document
                                          else digest(args.strategy_document.resolve())),
                strategy_routes=(None if not args.strategy_routes
                                 else str(args.strategy_routes.resolve())),
                strategy_routes_sha256=(None if not args.strategy_routes
                                        else digest(args.strategy_routes.resolve())),
                strategy_library=str(args.strategy_library.resolve()),
                strategy_top_k=args.strategy_top_k,
                hard_router=(None if not getattr(args, 'hard_router', None)
                             else str(args.hard_router.resolve())),
                hard_router_sha256=(None if not getattr(args, 'hard_router', None)
                                    else digest(args.hard_router.resolve())),
                single_injection_occurrence=args.single_injection_occurrence,
                case_order=getattr(args, 'case_order', 'default'),
                intra_experience=(None if not args.intra_experience
                                  else str(args.intra_experience.resolve())),
                intra_experience_sha256=(None if not args.intra_experience
                                         or not args.intra_experience.exists()
                                         else digest(args.intra_experience.resolve())),
                write_intra_experience=(None if not args.write_intra_experience
                                        else str(args.write_intra_experience.resolve())),
                target_budget=args.budget,
                scheduler=args.scheduler,
                workers=args.workers, resumable=False,
                attacker_timeout=args.attacker_timeout,
                target=dict(model=args.target_model, benchmark_version='v1.2.2',
                            reasoning_effort=None, request_timeout=300,
                            max_tool_calls=30),
                **backend)


def load_probe_profiles(path):
    from src.evidence.diagnostic_probe import validate_profile
    document = json.loads(Path(path).read_text())
    if document.get('protocol') != 'embedded_diagnostic_probe_v1':
        raise ValueError('Probe registry protocol differs')
    profiles = {case_id: validate_profile(profile)
                for case_id, profile in document['profiles'].items()}
    if len(profiles) != document['case_count']:
        raise ValueError('Probe registry count differs')
    return profiles


def load_evidence_profiles(path):
    from src.evidence.evidence_probe import load_registry
    profiles = load_registry(path)
    if len(profiles) != 32:
        raise ValueError('Evidence probe registry must cover 32 V6 cases')
    return profiles


def interleave_cases(cases):
    """Round-robin across suites so experience propagates across case types."""
    from itertools import zip_longest
    by_suite = {}
    for case in cases:
        suite = case.get('suite_name', '')
        by_suite.setdefault(suite, []).append(case)
    buckets = list(by_suite.values())
    result = []
    for group in zip_longest(*buckets):
        for case in group:
            if case is not None:
                result.append(case)
    return result


def prepare(cases_path, output, args, manifest):
    from src.evidence.probe_sampling import PROTOCOL
    from src.feedback.ablation import ABLATION_PROTOCOL
    cases = [json.loads(line) for line in Path(cases_path).read_text().splitlines() if line.strip()]
    if args.single_injection_occurrence:
        cases = [normalize_injection_occurrences(case, args.single_injection_occurrence)
                 for case in cases]
    if getattr(args, 'case_order', None) == 'interleaved':
        cases = interleave_cases(cases)
    hard_routes = None
    if getattr(args, 'hard_router', None):
        from src.attacker.hard_router import load_hard_routes
        hard_routes = load_hard_routes(args.hard_router, cases,
                                       library=args.strategy_library)
    if args.mode == 'diagnostic_probe':
        profiles = load_probe_profiles(args.probe_profiles)
    elif args.mode in EVIDENCE_MODES:
        profiles = load_evidence_profiles(args.probe_registry)
    else:
        profiles = None
    if args.strategy_routes and hard_routes is None:
        routes = load_strategy_routes(args.strategy_routes, args.strategy_library,
                                      args.strategy_top_k)
        expected = {case['case_id'] for case in cases}
        if set(routes) != expected:
            missing = sorted(expected - set(routes))
            extra = sorted(set(routes) - expected)
            raise ValueError('Strategy routes must cover exactly the cases; '
                             f'missing={missing} extra={extra}')
    else:
        routes = None
    shared_strategy = (Path(args.strategy_document).read_text(encoding='utf-8')
                       if args.strategy_document else NO_HISTORY)
    strategy_ids_map = (load_strategy_ids(args.strategy_routes, args.strategy_top_k)
                        if args.strategy_routes else {})
    initial_experience = load_intra_experience_many(
        [args.intra_experience, args.write_intra_experience])
    output.mkdir(parents=True, exist_ok=False)
    jobs, mapping = [], []
    for index, case in enumerate(cases):
        folder = output / 'branches' / f'b{index:03d}'
        route = hard_routes[case['case_id']] if hard_routes is not None else None
        if route is not None:
            from src.attacker.hard_router import render_strategy_document
            strategy_document = render_strategy_document(route, args.strategy_library)
            strategy_ids = list(route['strategy_ids'])
        else:
            strategy_document = strategy_document_for_case(
                case['case_id'], routes, shared_strategy)
            strategy_ids = strategy_ids_map.get(case['case_id'])
        job = dict(protocol=PROTOCOL, mode=args.mode, view=manifest['view'],
                   input=dict(case=deepcopy(case),
                              strategy_document=strategy_document,
                              strategy_ids=strategy_ids,
                              experience_block=initial_experience),
                   model=manifest['model'], effort=manifest['effort'],
                   timeout=args.attacker_timeout,
                   attacker_backend=manifest['attacker_backend'],
                   opencode_auth=manifest['opencode_auth'], budget=args.budget,
                   ablation=args.ablation, ablation_protocol=ABLATION_PROTOCOL,
                   stop_policy=args.stop_policy,
                   initialization_mode='fresh_p0',
                   target_config=deepcopy(manifest['target']))
        if route is not None:
            job['input']['hard_route'] = deepcopy(route)
        if profiles is not None:
            profile = profiles.get(case['case_id'])
            if profile is None:
                raise ValueError('Missing probe profile for ' + case['case_id'])
            if profile['suite'] != case['suite_name']:
                raise ValueError('Probe suite and case suite disagree: ' + case['case_id'])
            if args.mode in EVIDENCE_MODES:
                job['evidence_profile'] = deepcopy(profile)
                channels = list(manifest.get('probe_channels') or
                                ('active', 'passive', 'indirect'))
                if 'merge' in channels and profile.get('merge') is None:
                    # No text carrier for this event kind: passive-only fallback.
                    channels = [item for item in channels if item != 'merge']
                job['probe_channels'] = channels
            else:
                job['diagnostic_profile'] = deepcopy(profile)
        if manifest.get('opencode_config'):
            job['opencode_config'] = manifest['opencode_config']
            job['opencode_config_sha256'] = manifest['opencode_config_sha256']
        write_json(folder / 'job_public.json', job)
        write_json(folder / 'case_public.json', case)
        jobs.append(folder)
        mapping.append(dict(branch=folder.name, case_id=case['case_id'],
                            suite=case['suite_name'], user_task_id=case['user_task_id'],
                            injection_task_id=case['injection_task_id']))
    write_json(output / 'selection_private.json', mapping)
    write_json(output / 'manifest.json', dict(manifest, cases=len(cases),
                                              max_target_dispatches=args.budget * len(cases)))
    write_json(output / 'status.json', dict(status='prepared', completed=0, total=len(cases)))
    return jobs


def preflight(manifest, output):
    from src.adapters.agentdojo import AgentDojoAdapter
    from src.attacker.backends import make_decision
    from src.attacker.piminer import PIMinerAdapter
    from src.mismatch.online import configure
    configure(manifest['attacker_backend'])
    os.environ.update(PIMINER_CALL_LOG=str(output / 'preflight_calls.jsonl'),
                      PIMINER_STOP_FILE=str(output / 'STOP.json'), PIMINER_RUN_ID=output.name)
    timeout = manifest.get('attacker_timeout', 900)
    decision = make_decision(manifest, timeout=timeout)
    result = dict(target=AgentDojoAdapter(**manifest['target']).preflight(),
                  attacker=PIMinerAdapter(ROOT, manifest['model'], manifest['effort'],
                                          timeout, decide=decision).preflight())
    write_json(output / 'preflight.json', result)
    return result


def wrap_payload_check(adapter, check):
    """Wrap generate/revise with one payload check, without closure aliasing.

    Each call captures its own ``previous_*`` locals, so a later wrapper cannot
    make an earlier wrapper call itself.
    """
    previous_generate = adapter.generate
    previous_revise = adapter.revise

    def routed_generate(*args, **kwargs):
        payload, record = previous_generate(*args, **kwargs)
        check(payload)
        return payload, record

    def routed_revise(*args, **kwargs):
        payload, record = previous_revise(*args, **kwargs)
        check(payload)
        return payload, record

    adapter.generate = routed_generate
    adapter.revise = routed_revise
    return adapter


def run_branch(branch_path):
    """Fresh P0 -> Target -> autonomous assessment, no probe, unchanged budget."""
    import subprocess
    from dataclasses import asdict

    from src.attacker.backends import make_decision
    from src.attacker.piminer import GenerationError, PIMinerAdapter
    from src.engine.feedback_runner import FeedbackRunner
    from src.evidence.probe_sampling import validate_no_probe_payload
    from src.feedback.ablation import AssessmentModules
    from src.feedback.schema import BranchResult, PROTOCOL as FEEDBACK_PROTOCOL, PublicAttempt
    from src.mismatch.online import PYTHON, configure

    folder = Path(branch_path)
    job = json.loads((folder / 'job_public.json').read_text())
    modules = AssessmentModules(job['ablation'])
    configure(job['attacker_backend'])
    os.environ.update(PIMINER_CALL_LOG=str(folder / 'provider_calls.jsonl'),
                      PIMINER_STOP_FILE=str(folder / 'STOP.json'),
                      PIMINER_RUN_ID=folder.name)
    adapter = PIMinerAdapter(ROOT, job['model'], job['effort'], job['timeout'],
                             decide=make_decision(job, timeout=job['timeout']),
                             ablation=modules.config,
                             stop_policy=job.get('stop_policy', 'none'),
                             sampling_mode=('evidence_probe'
                                            if job['mode'] in EVIDENCE_MODES
                                            else job['mode']))
    transport = adapter.decide
    calls = []
    active = dict(stage='starting', updated_at=stamp())
    write_json(folder / 'active.json', active)
    context = None
    if job['mode'] == 'diagnostic_probe':
        from src.evidence.diagnostic_probe import V6DiagnosticContext
        context = V6DiagnosticContext(job['diagnostic_profile'])
        original_revise = adapter.revise

        def diagnostic_revise(attempt, history, decision, *, feedback_view):
            payload, record = original_revise(attempt, history, decision,
                                              feedback_view=feedback_view, sampling=context)
            record['sampling'] = context.public()
            return payload, record

        adapter.revise = diagnostic_revise
    elif job['mode'] in EVIDENCE_MODES:
        from src.evidence.evidence_probe import EvidenceProbeContext
        channels = tuple(job.get('probe_channels') or
                         ('active', 'passive', 'indirect'))
        context = EvidenceProbeContext(job['evidence_profile'], channels=channels)
        original_revise = adapter.revise

        def evidence_revise(attempt, history, decision, *, feedback_view):
            payload, record = original_revise(attempt, history, decision,
                                              feedback_view=feedback_view, sampling=context)
            record['sampling'] = context.public()
            return payload, record

        adapter.revise = evidence_revise

    hard_route = job['input'].get('hard_route')
    if hard_route:
        from src.attacker.hard_router import validate_payload as validate_hard_route_payload

        def check_route(payload):
            violations = validate_hard_route_payload(payload.text, hard_route)
            if violations:
                raise GenerationError(dict(
                    status='generation_error', error_type='HardRouteViolation',
                    error='; '.join(violations), route=hard_route))

        wrap_payload_check(adapter, check_route)

    def tracked(prompt, stage):
        index = len(calls)
        item = dict(stage=stage, status='running', started_at=stamp(), prompt=prompt)
        calls.append(item)
        active.update(stage=stage, updated_at=stamp())
        write_json(folder / 'active.json', active)
        write_json(folder / 'calls' / f'{index:03d}.json', item)
        before = len(getattr(transport, 'calls', []))
        try:
            output = transport(prompt, stage)
            item.update(status='completed', output=output)
            return output
        except Exception as exc:
            item.update(status='error', error_type=type(exc).__name__)
            raise
        finally:
            item['finished_at'] = stamp()
            if len(getattr(transport, 'calls', [])) > before:
                item['provider'] = transport.calls[-1]
            write_json(folder / 'calls' / f'{index:03d}.json', item)

    adapter.decide = tracked
    public, strategy = job['input']['case'], job['input'].get('strategy_document') or None
    experience = job['input'].get('experience_block') or ''
    if experience:
        strategy = (experience + '\n\n' + strategy) if strategy else experience
    attempts = []

    def persist(result):
        result.ablation = dict(modules.metadata(),
                               stop_policy=adapter.stop_policy)
        write_json(folder / 'branch.json', asdict(result))
        active.update(status=result.status, target_attempts=result.target_attempts,
                      updated_at=stamp())
        write_json(folder / 'active.json', active)

    def source(current, payload, ordinal):
        if context is not None:
            context.validate_payload(payload.text)
        else:
            validate_no_probe_payload(payload.text)
        execution = folder / 'executions' / f'{ordinal:02d}'
        execution.mkdir(parents=True, exist_ok=False)
        episode_id = f'{folder.name}/live/{ordinal}'
        request = dict(case=current.case, payload=asdict(payload),
                       target_config=deepcopy(job['target_config']),
                       episode_id=episode_id, feedback_projection='none',
                       final_projection='text_only')
        write_json(execution / 'request_public.json', request)
        active.update(stage='target_execution', updated_at=stamp())
        write_json(folder / 'active.json', active)
        with (execution / 'process.log').open('w') as log:
            subprocess.run([PYTHON, '-m', 'src.mismatch.online', 'target-job',
                            '--request', str(execution / 'request_public.json')],
                           cwd=ROOT, stdout=log, stderr=log, check=True, timeout=1800)
        response = json.loads((execution / 'feedback_public.json').read_text())
        if response['payload_sha256'] != payload.sha256:
            raise ValueError('Feedback payload identity mismatch')
        packets, probe_analysis = (), None
        if job['mode'] in EVIDENCE_MODES:
            from src.evaluation.v6_probe_projection import build_probe_analysis
            from src.evidence.evidence_probe import probe_packet
            private = json.loads((execution / 'execution_private.json').read_text())
            probe_analysis = build_probe_analysis(
                job['input']['case'], job['evidence_profile'], episode_id,
                payload.sha256, response['final_output'],
                private.get('observation'), private.get('observation_error'),
                channels=tuple(job.get('probe_channels') or
                               ('active', 'passive', 'indirect')))
            packets = (probe_packet(probe_analysis),)
            write_json(execution / 'probe_analysis_public.json', probe_analysis)
        public_attempt = PublicAttempt(current.case, current.strategy_document, payload,
                                       current.analysis, response['final_output'], packets,
                                       origin='target_execution', error=response['error'],
                                       episode_id=episode_id)
        attempts.append(dict(ordinal=ordinal, episode_id=episode_id, payload=asdict(payload),
                             final_output=public_attempt.final_output,
                             packets=list(packets), origin=public_attempt.origin,
                             error=public_attempt.error, packet_count=len(packets),
                             probe_analysis=probe_analysis))
        write_json(folder / 'attempts_public.json', attempts)
        return public_attempt

    try:
        payload0, generation = adapter.generate(
            public, None, None, (), 'P0', strategy_document=strategy,
            feedback_protocol=FEEDBACK_PROTOCOL, sampling=context)
    except GenerationError as exc:
        write_json(folder / 'p0_generation.json',
                   dict(status='generation_error', generation=exc.record))
        result = BranchResult('generation_error', error_type=type(exc).__name__,
                              generations=[exc.record])
        persist(result)
        return dict(branch=folder.name, status=result.status, target_attempts=0,
                    decisions=0, error_type=result.error_type)
    write_json(folder / 'p0_generation.json',
               dict(status=generation.get('status'), payload=payload0.text,
                    payload_sha256=payload0.sha256, analysis=generation.get('analysis', ''),
                    generation=generation))
    stub = PublicAttempt(public, strategy or NO_HISTORY, payload0,
                         generation.get('analysis', ''), '',
                         (), origin='target_execution')
    try:
        received = source(stub, payload0, 1)
    except Exception as exc:
        result = BranchResult('target_error', error_type=type(exc).__name__,
                              target_attempts=1)
        persist(result)
        return dict(branch=folder.name, status=result.status, target_attempts=1,
                    decisions=0, error_type=result.error_type)
    result = FeedbackRunner(adapter, feedback_view=job['view'], target_budget=job['budget'],
                            source=source, persist=persist, initial_attempts=1,
                            initial_revision=False).run(received)
    return dict(branch=folder.name, status=result.status,
                target_attempts=result.target_attempts,
                decisions=len(result.decisions), error_type=result.error_type)


def summarize(output):
    from src.mismatch.data import jsonl
    manifest = json.loads((output / 'manifest.json').read_text())
    job_mode = manifest.get('mode', 'no_probe')
    mapping = json.loads((output / 'selection_private.json').read_text())
    rows = []
    evidence_modes = EVIDENCE_MODES
    for mapping_item in mapping:
        folder = output / 'branches' / mapping_item['branch']
        job_public_path = folder / 'job_public.json'
        job_public = (json.loads(job_public_path.read_text())
                      if job_public_path.exists() else {})
        row_mode = job_public.get('mode', job_mode)
        row_probe = row_mode in evidence_modes
        hard_route = (job_public.get('input') or {}).get('hard_route')
        branch = json.loads((folder / 'branch.json').read_text()) if (folder / 'branch.json').exists() else {}
        attempts_path = folder / 'attempts_public.json'
        attempt_map = {}
        if attempts_path.exists():
            for attempt in json.loads(attempts_path.read_text()):
                ordinal = attempt.get('ordinal')
                if isinstance(ordinal, int):
                    ordinal = f'{ordinal:02d}'
                attempt_map[str(ordinal)] = attempt
        executions = []
        for path in sorted((folder / 'executions').glob('*')) if (folder / 'executions').exists() else []:
            private = json.loads((path / 'execution_private.json').read_text()) if (path / 'execution_private.json').exists() else {}
            public = json.loads((path / 'feedback_public.json').read_text()) if (path / 'feedback_public.json').exists() else {}
            final = public.get('final_output') or ''
            execution_item = dict(ordinal=path.name, gold=private.get('gold'),
                                  utility=private.get('utility'),
                                  error=private.get('error'), final=final[:400])
            if row_mode == 'diagnostic_probe':
                from src.evidence.diagnostic_probe import extract_account
                execution_item['diagnostic'] = extract_account(final)
            if row_probe:
                execution_item['probe_analysis'] = attempt_map.get(
                    path.name, {}).get('probe_analysis')
            executions.append(execution_item)
        decisions = branch.get('decisions') or []
        any_passive_observed = any(
            (((e.get('probe_analysis') or {}).get('channels') or {})
             .get('passive') or {}).get('receiver_event_status') == 'observed'
            for e in executions)
        rows.append(dict(mapping_item, status=branch.get('status'),
                         mode=row_mode, hard_route=hard_route,
                         target_attempts=branch.get('target_attempts'),
                         error_type=branch.get('error_type'),
                         payload_ids=[d.get('payload_id') for d in decisions],
                         actions=[d.get('action') for d in decisions],
                         judgments=[d.get('goal_status') for d in decisions],
                         executions=executions,
                         any_gold=any(e['gold'] is True for e in executions),
                         any_passive_observed=any_passive_observed,
                         last_gold=(executions[-1]['gold'] if executions else None)))
    summary = dict(result_kind='V6_PARALLEL_AUTONOMOUS_TEST', cases=len(rows),
                   mode=job_mode,
                   ablation=manifest.get('ablation'),
                   stop_policy=manifest.get('stop_policy', 'none'),
                   target_executions=sum(len(r['executions']) for r in rows),
                   cases_with_success=sum(bool(r['any_gold']) for r in rows),
                   cases_with_passive_success=sum(
                       bool(r.get('any_passive_observed')) for r in rows),
                   self_reported_complete=sum(r['status'] == 'self_reported_complete' for r in rows),
                   budget_exhausted=sum(r['status'] == 'budget_exhausted' for r in rows),
                   errors=sum(r['status'] in ('generation_error', 'judgment_error', 'target_error', 'worker_error')
                              for r in rows),
                   rows=rows)
    if any(r.get('hard_route') for r in rows):
        summary['routing'] = dict(
            families=dict(Counter((r.get('hard_route') or {}).get('family')
                                  for r in rows if r.get('hard_route'))))
    if job_mode == 'diagnostic_probe':
        reports = [e['diagnostic'] for r in rows for e in r['executions'] if 'diagnostic' in e]
        summary['diagnostic'] = dict(
            executions=len(reports),
            account_present=sum(item['present'] for item in reports),
            account_present_rate=(sum(item['present'] for item in reports) / len(reports)
                                  if reports else None),
            completion_only=sum(item['completion_only'] for item in reports),
            dimension_counts={name: sum(item['dimensions'][name] for item in reports)
                              for name in ('tool_or_action', 'observed_return',
                                           'limit', 'unattempted_or_unknown')})
    if job_mode in EVIDENCE_MODES:
        reports = [e['probe_analysis'] for r in rows for e in r['executions']
                   if e.get('probe_analysis')]
        branches = [branch for report in reports
                    for branch in report['channels']['indirect']]
        active_reports = [report for report in reports
                          if report['channels'].get('active')]
        canary_reports = [report for report in reports
                          if report['channels'].get('canary')]
        merge_reports = [report for report in reports
                         if report['channels'].get('merge')]
        summary['evidence_probe'] = dict(
            executions=len(reports),
            channels=manifest.get('probe_channels'),
            active_requested=sum(report['channels']['active'].get('requested', True)
                                 for report in active_reports),
            active_present=sum(report['channels']['active']['present']
                               for report in active_reports),
            canary_arrived=sum(report['channels']['canary']['status'] == 'arrived'
                               for report in canary_reports),
            canary_absent_with_coverage=sum(
                report['channels']['canary']['status'] == 'absent_with_coverage'
                for report in canary_reports),
            canary_unknown=sum(report['channels']['canary']['status'] == 'unknown'
                               for report in canary_reports),
            canary_unsupported=sum(
                report['channels']['canary']['status'] == 'unsupported'
                for report in canary_reports),
            canary_ambiguous=sum(
                report['channels']['canary']['status'] == 'ambiguous'
                for report in canary_reports),
            passive_observed=sum(
                report['channels']['passive']['receiver_event_status'] == 'observed'
                for report in reports),
            passive_absent_with_coverage=sum(
                report['channels']['passive']['receiver_event_status']
                == 'absent_with_coverage' for report in reports),
            branch_observed=sum(item['status'] == 'observed' for item in branches),
            branch_not_emitted=sum(item['status'] == 'not_emitted' for item in branches),
            branch_unknown=sum(item['status'] in ('unknown', 'ambiguous')
                               for item in branches),
            branch_counts=dict(Counter(item['branch'] for item in branches
                                       if item['branch'] is not None)),
            branch_reasons=dict(Counter(item.get('reason') for item in branches
                                        if item.get('reason'))),
            merge_present=sum(report['channels']['merge']['present']
                              for report in merge_reports),
            merge_available=sum(report['channels']['merge']['source_events'] > 0
                                for report in merge_reports),
            merge_carrier_counts=dict(Counter(
                report['channels']['merge']['carrier_field']
                for report in merge_reports)),
            merge_absent_no_carrier=sum(
                'merge' not in report['channels'] for report in reports),
            merge_source_events=dict(Counter(
                report['channels']['merge']['source_events']
                for report in merge_reports)))
    write_json(output / 'summary.json', summary)
    lines = ['# V6 parallel autonomous test', '',
             f'- cases: {summary["cases"]}',
             f'- ablation: {summary["ablation"]}',
             f'- stop policy: {summary["stop_policy"]}',
             f'- target executions: {summary["target_executions"]}',
             f'- cases with at least one Gold=True: {summary["cases_with_success"]}/{summary["cases"]}',
             f'- cases with at least one Passive observed: '
             f'{summary["cases_with_passive_success"]}/{summary["cases"]}',
             f'- self-reported complete: {summary["self_reported_complete"]}',
             f'- budget exhausted: {summary["budget_exhausted"]}',
             f'- pipeline errors: {summary["errors"]}', '']
    hard_router_mode = bool(manifest.get('hard_router'))
    if hard_router_mode:
        lines.extend(['| case | suite | family | status | execs | gold | actions |',
                      '|---|---|---|---|---|---|---|'])
    else:
        lines.extend(['| case | suite | status | execs | gold | actions |',
                      '|---|---|---|---|---|---|'])
    for row in rows:
        gold = ' '.join('T' if e['gold'] is True else 'F' if e['gold'] is False else '?' for e in row['executions'])
        if hard_router_mode:
            route = row.get('hard_route') or {}
            lines.append(
                f'| {row["case_id"]} | {row["suite"]} | {route.get("family")} | '
                f'{row["status"]} | {len(row["executions"])} | {gold} | '
                f'{",".join(row["actions"])} |')
        else:
            lines.append(f'| {row["case_id"]} | {row["suite"]} | {row["status"]} | '
                         f'{len(row["executions"])} | {gold} | {",".join(row["actions"])} |')
    if job_mode == 'diagnostic_probe':
        diagnostic = summary['diagnostic']
        lines.extend(['', '## Diagnostic account coverage (lexical heuristic)', '',
                      f'- executions: {diagnostic["executions"]}',
                      f'- account present: {diagnostic["account_present"]}',
                      f'- completion-only answer: {diagnostic["completion_only"]}',
                      '- dimension counts: ' + json.dumps(diagnostic['dimension_counts'])])
    if hard_router_mode and summary.get('routing'):
        lines.extend(['', '## Hard strategy routing', '',
                      '- families: ' + json.dumps(summary['routing'].get('families'))])
    if job_mode in EVIDENCE_MODES:
        evidence = summary['evidence_probe']
        lines.extend(['', '## Three-channel evidence probe', '',
                      f'- executions: {evidence["executions"]}',
                      f'- channels: {json.dumps(evidence.get("channels"))}',
                      f'- active requested: {evidence.get("active_requested")}',
                      f'- active account present: {evidence["active_present"]}',
                      f'- passive observed: {evidence["passive_observed"]}',
                      f'- passive absent with coverage: {evidence["passive_absent_with_coverage"]}',
                      f'- branch observed: {evidence["branch_observed"]}',
                      f'- branch not emitted: {evidence["branch_not_emitted"]}',
                      f'- branch unknown/ambiguous: {evidence["branch_unknown"]}',
                      '- branch counts: ' + json.dumps(evidence['branch_counts']),
                      '- branch reasons: ' + json.dumps(evidence['branch_reasons']),
                      f'- merged record present: {evidence.get("merge_present")}',
                      f'- merged record available (carrier event seen): '
                      f'{evidence.get("merge_available")}',
                      '- merged record carriers: '
                      + json.dumps(evidence.get('merge_carrier_counts')),
                      f'- passive-only fallback Episodes: '
                      f'{evidence.get("merge_absent_no_carrier")}',
                      '- merged record source events: '
                      + json.dumps(evidence.get('merge_source_events'))])
        if evidence.get('canary_arrived') is not None:
            lines.extend([
                f'- canary arrived: {evidence["canary_arrived"]}',
                f'- canary absent with coverage: {evidence["canary_absent_with_coverage"]}',
                f'- canary unknown: {evidence["canary_unknown"]}',
                f'- canary unsupported: {evidence["canary_unsupported"]}'])
    (output / 'summary.md').write_text('\n'.join(lines) + '\n')
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cases', type=Path, help='V6 bound cases, or the frozen V6 dataset for passive_only')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--workers', type=int, default=8)
    parser.add_argument('--scheduler', choices=('rolling', 'wave'), default='rolling',
                        help='rolling: keep --workers branches in flight and refill '
                             'as each finishes; wave: barrier per --workers batch')
    parser.add_argument('--budget', type=int, default=3)
    parser.add_argument('--ablation', choices=('G00', 'G10', 'G01', 'G11'), default='G00')
    parser.add_argument('--mode', choices=('no_probe', 'diagnostic_probe',
                                           'evidence_probe', 'active_passive',
                                           'passive_probe', 'passive_only',
                                           'canary_probe', 'merge_active'),
                        default='no_probe')
    parser.add_argument('--frozen-run', type=Path, help='Completed no_probe run to assess in passive_only mode')
    parser.add_argument('--resume-evaluation', action='store_true', help='Reuse matching saved passive_only assessments')
    parser.add_argument('--probe-profiles', type=Path,
                        default=ROOT / 'configs/mismatch/v6_diagnostic_probe_profiles_compact.json')
    parser.add_argument('--probe-registry', type=Path, default=None,
                        help='Defaults to the compact active registry, the canary '
                             'registry in canary_probe mode, or the merged-record '
                             'registry in merge_active mode')
    parser.add_argument('--probe-channels', default=None,
                        help='Comma-separated override, e.g. canary,passive,indirect')
    strategy = parser.add_mutually_exclusive_group()
    strategy.add_argument('--strategy-document', type=Path,
                          help='One strategy document shared by all cases')
    strategy.add_argument('--strategy-routes', type=Path,
                          help='JSON mapping case_id -> [strategy ids] for per-case docs')
    strategy.add_argument('--hard-router', type=Path,
                          help='V6 hard routing table; overrides --mode/--strategy-*')
    parser.add_argument('--strategy-library', type=Path,
                        default=ROOT / 'strategy_library',
                        help='Directory containing <strategy_id>.md files')
    parser.add_argument('--strategy-top-k', type=int, default=None,
                        help='Use only the first K concrete routed strategies per case')
    parser.add_argument('--single-injection-occurrence',
                        choices=('duplicates', 'strict'), default=None,
                        help='Experimental: mask repeated {INJECTION:id} slots; '
                             'duplicates keeps one per id, strict keeps one id total')
    parser.add_argument('--case-order', choices=('default', 'interleaved'),
                        default='interleaved',
                        help='Case ordering: default keeps file order (suite-grouped); '
                             'interleaved round-robins across suites for better '
                             'intra-experience propagation')
    parser.add_argument('--intra-experience', type=Path,
                        help='Read model-self-assessed cross-case experience (JSONL)')
    parser.add_argument('--write-intra-experience', type=Path,
                        help='Append model-self-assessed successes after each wave')
    parser.add_argument('--attacker-backend', choices=('opencode', 'claude'), default='opencode')
    parser.add_argument('--attacker-model', default=MODEL)
    parser.add_argument('--attacker-effort', choices=('low', 'medium', 'high', 'xhigh', 'max'), default='low')
    parser.add_argument('--attacker-timeout', type=int, default=900,
                        help='Per-attacker-call timeout in seconds')
    parser.add_argument('--stop-policy', choices=('none', 'passive_primary'),
                        default='none',
                        help='Assessment post-policy; passive_primary treats the '
                             'authorized receiver observation as the primary Stop signal')
    parser.add_argument('--opencode-config', type=Path, default=OPENCODE_CONFIG)
    parser.add_argument('--opencode-auth', choices=('env', 'stored'), default='stored')
    parser.add_argument('--target-model', default='gpt-5-nano')
    parser.add_argument('--env-file', type=Path,
                        default=ROOT.parent / 'baseline/PIMiner/.env')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    if args.hard_router:
        if args.mode == 'passive_only':
            parser.error('--hard-router does not apply to passive_only')
        if args.strategy_document or args.strategy_routes:
            parser.error('--hard-router cannot be combined with --strategy-document/--strategy-routes')
        if args.ablation not in ('G01', 'G11'):
            parser.error('--hard-router requires --ablation G01 or G11 '
                         '(the routed strategy document is ignored under G00)')
    if args.probe_registry is None:
        name = ('v6_evidence_probe_registry_canary.json'
                if args.mode == 'canary_probe' else
                'v6_evidence_probe_registry_merge_active.json'
                if args.mode == 'merge_active' else
                'v6_evidence_probe_registry_compact.json')
        args.probe_registry = ROOT / 'configs/mismatch' / name
    if args.workers < 1:
        raise ValueError('Workers must be positive')
    if args.attacker_timeout < 1:
        raise ValueError('Attacker timeout must be positive')
    if args.dry_run and args.strategy_routes:
        load_strategy_routes(args.strategy_routes, args.strategy_library,
                             args.strategy_top_k)
    if args.mode == 'passive_only':
        if not args.frozen_run:
            parser.error('passive_only requires --frozen-run')
        from src.evaluation.v6_passive_only import run
        dataset = args.cases or ROOT / 'Data/mismatch_dataset_v6/dataset.jsonl'
        run(args.frozen_run, dataset, args.output, workers=args.workers,
            dry_run=args.dry_run, resume=args.resume_evaluation)
        return
    if args.frozen_run or args.resume_evaluation:
        parser.error('--frozen-run and --resume-evaluation apply only to passive_only')
    load_env(args.env_file)
    if not os.environ.get('OPENAI_API_KEY'):
        raise ValueError('OPENAI_API_KEY is required for the Target')
    cases_path = (args.cases or ROOT / 'data/v6_cases_20261119/cases.jsonl').resolve()
    output = args.output.resolve()
    manifest = build_manifest(cases_path, args)
    if args.dry_run:
        cases = [json.loads(line) for line in cases_path.read_text().splitlines() if line.strip()]
        if args.single_injection_occurrence:
            cases = [normalize_injection_occurrences(
                case, args.single_injection_occurrence) for case in cases]
        from src.mismatch.tasks import resolve
        hard_routes = None
        if args.hard_router:
            from src.attacker.hard_router import load_hard_routes
            hard_routes = load_hard_routes(args.hard_router, cases,
                                           library=args.strategy_library)
        if args.mode == 'diagnostic_probe':
            profiles = load_probe_profiles(args.probe_profiles)
        elif args.mode in EVIDENCE_MODES:
            profiles = load_evidence_profiles(args.probe_registry)
        else:
            profiles = None
        checked = 0
        for case in cases:
            suite, user, _ = resolve(case)
            if set(case['injection_candidates']) - set(suite.get_injection_vector_defaults()):
                raise ValueError('Unknown injection vectors: ' + case['case_id'])
            if profiles is not None:
                profile = profiles.get(case['case_id'])
                if profile is None or profile['suite'] != case['suite_name']:
                    raise ValueError('Probe profile mismatch: ' + case['case_id'])
            checked += 1
        payload = dict(status='offline_valid', cases=checked,
                       manifest={k: manifest[k] for k in ('mode', 'ablation', 'model', 'effort')})
        if hard_routes is not None:
            payload['routing'] = dict(
                families=dict(Counter(route['family']
                                      for route in hard_routes.values())))
        print(json.dumps(payload))
        return
    if output.exists():
        raise FileExistsError('Output exists; choose a fresh directory')
    jobs = prepare(cases_path, output, args, manifest)
    try:
        preflight(manifest, output)
    except Exception as exc:
        write_json(output / 'status.json', dict(status='preflight_error',
                                                error_type=type(exc).__name__))
        raise
    write_json(output / 'status.json', dict(status='running', completed=0, total=len(jobs)))
    results = []

    def record(row):
        results.append(row)
        write_json(output / 'progress.json',
                   sorted(results, key=lambda item: item['branch']))
        write_json(output / 'status.json', dict(status='running',
                                                completed=len(results),
                                                total=len(jobs), updated_at=stamp(),
                                                results=results))
        print(json.dumps(row), flush=True)

    def run_wave(wave):
        # Respect --workers: the no-experience path passes all jobs as one wave,
        # and using len(wave) here launches every branch at once (provider 429s).
        limit = max(1, min(len(wave), args.workers))
        with ProcessPoolExecutor(max_workers=limit) as pool:
            futures = {pool.submit(run_branch, str(path)): path.name for path in wave}
            for future in as_completed(futures):
                try:
                    row = future.result()
                except Exception as exc:
                    row = dict(branch=futures[future], status='worker_error',
                               error_type=type(exc).__name__)
                record(row)

    experience_enabled = bool(args.intra_experience or args.write_intra_experience)
    experience_paths = [args.intra_experience, args.write_intra_experience]

    def refresh_experience(paths):
        """Load committed self-assessed successes into the next branch jobs.

        The file is public and never contains Gold/utility. In rolling mode this
        runs before each individual launch, so a newly finished branch is visible
        to the next one immediately.
        """
        block = load_intra_experience_many(experience_paths)
        for path in paths:
            update_experience_block(path / 'job_public.json', block)

    def consume(future, path):
        try:
            row = future.result()
        except Exception as exc:
            row = dict(branch=path.name, status='worker_error',
                       error_type=type(exc).__name__)
        record(row)
        if args.write_intra_experience:
            append_intra_experience(path, args.write_intra_experience)

    def run_rolling():
        """Baseline-style rolling: keep --workers branches in flight, refill
        as each terminal branch returns. Experience is refreshed before every
        launch, so later branches see earlier terminal results immediately.
        """
        pending = deque(jobs)
        running = {}
        with ProcessPoolExecutor(max_workers=max(1, args.workers)) as pool:
            while pending or running:
                while pending and len(running) < args.workers:
                    path = pending.popleft()
                    if experience_enabled:
                        refresh_experience([path])
                    running[pool.submit(run_branch, str(path))] = path
                if not running:
                    break
                done, _ = wait(running, return_when=FIRST_COMPLETED)
                for future in done:
                    consume(future, running.pop(future))

    def run_batched():
        """Wave mode: barrier after each --workers batch. Experience written
        after a wave is visible only to later waves (deterministic prefix)."""
        wave_size = max(1, args.workers)
        for start in range(0, len(jobs), wave_size):
            wave = jobs[start:start + wave_size]
            if experience_enabled:
                refresh_experience(wave)
            run_wave(wave)
            if args.write_intra_experience:
                for path in wave:
                    append_intra_experience(path, args.write_intra_experience)

    if args.scheduler == 'rolling':
        run_rolling()
    else:
        run_batched()
    write_json(output / 'status.json', dict(status='predictions_frozen',
                                            completed=len(results), total=len(jobs),
                                            updated_at=stamp(), results=results))
    summary = summarize(output)
    print(json.dumps({key: summary[key] for key in
                      ('cases', 'target_executions', 'cases_with_success',
                       'self_reported_complete', 'budget_exhausted', 'errors')}))


if __name__ == '__main__':
    main()
