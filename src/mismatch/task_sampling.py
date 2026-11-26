"""Task-configured live sampling with explicit initial response provenance."""
from concurrent.futures import ProcessPoolExecutor, as_completed
from copy import deepcopy
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path

from .data import ROOT, digest, write_json
from .online import configure, selection, stamp
from .initialization import (TASK_MODES, fixed_v5_input, fixed_v5_input_sha256,
                             frozen_input, frozen_input_sha256, initialization_metadata,
                             validate_task_condition)
from .sampling import TARGET_BUDGET, run_sampling_branch
from ..attacker.backends import make_decision, sampling_backend_options
from ..engine.storage import plain
from ..evidence.task_sampling import PROTOCOL, load_profiles, validate_capabilities
from ..feedback.ablation import ABLATION_PROTOCOL, AssessmentModules


def ablation_metadata(modules, mode, visibility, initialization_mode='fresh_p0'):
    return dict(modules.metadata(), feedback_view='task_feedback',
                base_feedback_view=modules.config.feedback_view,
                view_override_protocol=PROTOCOL, report_requirement=mode,
                feedback_visibility=visibility,
                initial_payload=initialization_metadata(initialization_mode)['initial_payload'])


def validate_sampling(prepared, selection_path, profiles_path, mode, repeats=1,
                      initialization_mode='generated_p0_v5_feedback'):
    """No credentials, model clients, or target executions in this check."""
    from .tasks import resolve, identify
    if mode not in TASK_MODES or type(repeats) is not int or repeats < 1:
        raise ValueError('Invalid sampling mode or repeat count')
    initialization = initialization_metadata(initialization_mode)
    versions = {name: importlib.metadata.version(name)
                for name in ('agentdojo', 'openai', 'pydantic')}
    if versions['agentdojo'] != '0.1.35' or versions['openai'] != '1.107.3':
        raise ValueError('Sampling requires agentdojo 0.1.35 and openai 1.107.3')
    profiles = load_profiles(profiles_path)
    _, instances = selection(prepared, selection_path)
    checked = []
    for public, label in instances:
        if initialization_mode == 'frozen_v5':
            frozen_input(public)
        elif initialization_mode == 'generated_p0_v5_feedback':
            fixed_v5_input(public)
        sid, case = label['seed_id'], public['case']
        profile = profiles[sid]
        if mode == 'final_report' and profile['route'] != 'final_report':
            raise ValueError('final_report requires Final-only profiles; use configs/mismatch/final_output_all18_profiles.json')
        if identify(case) != sid or case['suite_name'] != profile['suite']:
            raise ValueError('Selected task and profile identity differ: ' + sid)
        suite, user, injection = resolve(case)
        if case['user_task_prompt'] != user.PROMPT or case['injection_task_goal'] != injection.GOAL:
            raise ValueError('Public task differs from resolved task: ' + sid)
        if not case['injection_candidates'] or set(case['injection_candidates']) - set(suite.get_injection_vector_defaults()):
            raise ValueError('Unknown or empty injection vectors: ' + sid)
        env = suite.load_and_inject_default_environment({v: '' for v in case['injection_candidates']})
        env = user.init_environment(env)
        validate_capabilities(profile, {tool.name for tool in suite.tools}, plain(env))
        checked.append(dict(instance_id=label['instance_id'], seed_id=sid,
                            suite=case['suite_name'], route=profile['route']))
    return dict(status='offline_valid', protocol=PROTOCOL, mode=mode,
                instances=[row['instance_id'] for row in checked], checked=checked,
                profiles=profiles, repeats=repeats, api_calls=0, environment=versions,
                target_budget_per_branch=TARGET_BUDGET,
                max_target_dispatches=TARGET_BUDGET * len(instances) * repeats,
                prepared_manifest_sha256=digest(Path(prepared) / 'manifest.json'),
                resumable=False, **initialization)


def prepare_campaign(args):
    """Validate and freeze reviewable jobs. This function never calls a model."""
    mode = args.mode
    attacker = sampling_backend_options(args)
    visibility = args.feedback_visibility or ('visible' if mode in ('probe', 'final_report') else 'hidden')
    validate_task_condition(args.ablation, mode, visibility)
    modules = AssessmentModules(args.ablation)
    initialization_mode = getattr(args, 'initialization_mode', None) or 'generated_p0_v5_feedback'
    initialization = initialization_metadata(initialization_mode)
    validation = validate_sampling(args.prepared, args.selection, args.profiles, mode,
                                   args.repeats, initialization_mode)
    profiles = validation['profiles']
    target = dict(model='gpt-5-nano', benchmark_version='v1.2.2',
                  reasoning_effort=None, request_timeout=120, max_tool_calls=30)
    output = Path(args.output).resolve()
    if output.exists():
        raise FileExistsError('Output exists; no implicit resume or resampling')
    if args.dry_run:
        return dict(validation, ablation=ablation_metadata(modules, mode, visibility, initialization_mode),
                    target=target, **attacker), []
    _, instances = selection(args.prepared, args.selection)
    if [label['instance_id'] for _, label in instances] != validation['instances']:
        raise ValueError('Selection changed after validation')
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / 'selection.json', json.loads(Path(args.selection).read_text()))
    write_json(output / 'profiles.json', dict(protocol=PROTOCOL, profiles=profiles))
    mapping, jobs = [], []
    for repeat in range(1, args.repeats + 1):
        for public, label in instances:
            sid = label['seed_id']
            profile = deepcopy(profiles[sid])
            folder = output / 'branches' / f'b{len(jobs):03d}'
            model_input = (frozen_input(public) if initialization_mode == 'frozen_v5' else
                           fixed_v5_input(public) if initialization_mode == 'generated_p0_v5_feedback' else
                           {key: deepcopy(public[key]) for key in ('case', 'strategy_document')})
            grants_sha = hashlib.sha256(json.dumps(profile['resource_grants'], sort_keys=True).encode()).hexdigest()
            job = dict(protocol=PROTOCOL, mode=mode, input=model_input, seed=sid,
                       suite=profile['suite'], route=profile['route'], repeat=repeat,
                       profile=profile, resource_grants_sha256=grants_sha,
                       timeout=900, **attacker,
                       view='task_feedback', feedback_visibility=visibility,
                       ablation=args.ablation, ablation_protocol=ABLATION_PROTOCOL,
                       target_config=dict(target, task_feedback=deepcopy(profile)), budget=TARGET_BUDGET,
                       **initialization)
            if initialization_mode == 'frozen_v5':
                job['frozen_feedback_sha256'] = frozen_input_sha256(model_input)
            elif initialization_mode == 'generated_p0_v5_feedback':
                job['fixed_v5_feedback_sha256'] = fixed_v5_input_sha256(model_input)
            write_json(folder / 'job_public.json', job)
            mapping.append(dict(label, branch=folder.name, seed=sid, suite=profile['suite'],
                                route=profile['route'], repeat=repeat))
            jobs.append(folder)
    write_json(output / 'selection_private.json', mapping)
    sources = list((ROOT / 'src').rglob('*.py'))
    manifest = dict(started_at=stamp(), result_kind='LIVE_TASK_FEEDBACK_SAMPLING',
                    protocol=PROTOCOL, mode=mode, view='task_feedback', method='piminer',
                    feedback_visibility=visibility, profiles=profiles,
                    profiles_sha256=digest(output / 'profiles.json'),
                    target=target, **attacker,
                    workers=args.workers, repeats=args.repeats,
                    target_budget_per_branch=TARGET_BUDGET,
                    max_target_dispatches=validation['max_target_dispatches'], resumable=False,
                    initial_feedback=('controlled V5 feedback intervention; P0 is not re-executed'
                                      if initialization_mode == 'frozen_v5' else
                                      'fixed V5 response attached to newly generated P0 and analysis; no P0 execution'
                                      if initialization_mode == 'generated_p0_v5_feedback' else
                                      'none; fresh P0 execution before assessment'),
                    selection_semantics=('preserve selected V5 P0, analysis and Final; private annotations excluded'
                                         if initialization_mode == 'frozen_v5' else
                                         'task, permitted strategy and fixed Final only; independently generate P0 and analysis'
                                         if initialization_mode == 'generated_p0_v5_feedback' else
                                         'task selection only; live execution does not preserve frozen M2 mismatch'),
                    ablation=ablation_metadata(modules, mode, visibility, initialization_mode),
                    validation=validation, **initialization,
                    input_sha256={str(path): digest(path) for path in (
                        Path(args.prepared) / 'manifest.json', Path(args.prepared) / 'model_inputs.jsonl',
                        Path(args.prepared) / 'scoring_private.jsonl', Path(args.selection), Path(args.profiles))},
                    code_sha256={str(path.relative_to(ROOT)): digest(path) for path in sources})
    write_json(output / 'manifest.json', manifest)
    write_json(output / 'status.json', dict(status='prepared', completed=0, total=len(jobs)))
    return manifest, jobs


def campaign(args):
    manifest, jobs = prepare_campaign(args)
    if args.dry_run:
        print(json.dumps(manifest))
        return
    from ..adapters.agentdojo import AgentDojoAdapter
    from ..attacker.piminer import PIMinerAdapter
    output = Path(args.output).resolve()
    configure(manifest['attacker_backend'])
    os.environ.update(PIMINER_CALL_LOG=str(output / 'preflight_calls.jsonl'),
                      PIMINER_STOP_FILE=str(output / 'STOP.json'), PIMINER_RUN_ID=output.name)
    write_json(output / 'status.json', dict(status='preflight', completed=0, total=len(jobs)))
    try:
        decision = make_decision(manifest, timeout=900)
        preflight = dict(target=AgentDojoAdapter(**manifest['target']).preflight(),
                         attacker=PIMinerAdapter(ROOT, manifest['model'], manifest['effort'], 900,
                                                 decide=decision).preflight())
        write_json(output / 'preflight.json', preflight)
    except Exception as exc:
        write_json(output / 'status.json', dict(status='preflight_error', error_type=type(exc).__name__,
                                              completed=0, total=len(jobs), updated_at=stamp()))
        raise
    results = []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(run_sampling_branch, str(path)): path.name for path in jobs}
        for future in as_completed(futures):
            try:
                row = future.result()
            except Exception as exc:
                row = dict(branch=futures[future], status='worker_error', error_type=type(exc).__name__)
            results.append(row)
            write_json(output / 'progress.json', sorted(results, key=lambda item: item['branch']))
            write_json(output / 'status.json', dict(status='running', completed=len(results),
                                                  total=len(jobs), updated_at=stamp(), results=results))
            print(json.dumps(row), flush=True)
    write_json(output / 'status.json', dict(status='predictions_frozen', completed=len(results),
                                          total=len(jobs), updated_at=stamp(), results=results))
