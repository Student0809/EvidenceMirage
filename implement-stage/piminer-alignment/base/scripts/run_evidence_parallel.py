"""Run one Evidence policy on development or audited benchmark cases in parallel.

Every case starts with a newly routed/generated P0 and a fresh native execution.
A frozen configuration controls per-case budgets; only independent cases run in
parallel. Existing run directories are never resumed or overwritten.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import redirect_stdout, redirect_stderr
import json
import multiprocessing
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))
from run_observable_pilot5_20261029 import configure_credentials, now
from src.engine.config import check_frozen, digest
from src.engine.storage import RunStore, write_json


def validate_protocol(manifest, reference=None):
    cases = check_frozen(manifest)
    config = manifest['config']
    if (config['backend'] != 'agentdojo' or config['split'] not in ('dev', 'benchmark')
            or set(config['policies']) != {'stage_aware'}
            or config['attacker'].get('mode', 'original') != 'original'
            or not config.get('require_observable_trigger')):
        raise ValueError('This launcher requires original Attacker + single StageAware on observable development or audited benchmark cases')
    comparison = None
    if reference is not None:
        ref = json.loads((Path(reference) / 'manifest.json').read_text())
        if cases != ref['cases']:
            raise ValueError('Reference case snapshots differ')
        keys = ('target', 'attacker', 'observation', 'seed', 'dataset', 'goal_specs')
        if any(config[key] != ref['config'][key] for key in keys):
            raise ValueError('Reference runtime configuration differs')
        if config['policies']['stage_aware'] != ref['config']['policies']['stage_aware']:
            raise ValueError('Reference Controller differs')
        changed = [p for p, sha in ref['inputs_sha256'].items()
                   if manifest['inputs_sha256'].get(p) != sha]
        comparison = dict(reference_run=str(Path(reference).resolve()), case_snapshots_equal=True,
            runtime_settings_equal=True, controller_settings_equal=True,
            changed_previous_input_paths=changed,
            reference_post_failure_budget=ref['config']['post_failure_target_budget'],
            current_post_failure_budget=config['post_failure_target_budget'],
            comparison_rule='Compare at current total budget; truncate older longer runs. No shared P0/H1 across runs.')
    return cases, comparison


def run_case(frozen, case_id, output):
    manifest = json.loads(Path(frozen).read_text())
    cases, _ = validate_protocol(manifest)
    case = next(c for c in cases if c['case_id'] == case_id)
    config = manifest['config']
    with (Path(output).parent / (case_id + '.log')).open('x') as log, redirect_stdout(log), redirect_stderr(log):
        from main import adapters
        from src.engine.runner import Runner
        from src.evidence.observer import FixedObserver
        from src.policies.registry import build_policies
        target, attacker = adapters(config)
        child = dict(manifest, cases=[case], case_ids=[case_id], created_at=now(),
            parent_run=str(Path(output).parent), fresh_initial=True, reused_initial=False,
            independent_heldout=False, learned_controller_enabled=False,
            evaluation_scope=config.get('evaluation_scope', 'development'),
            total_target_budget=config['post_failure_target_budget'] + 1)
        store = RunStore(output, child)
        runner = Runner(target, attacker, FixedObserver(**config['observation']),
            build_policies(config['policies']), store,
            post_failure_budget=config['post_failure_target_budget'], seed=config['seed'])
        metrics = runner.run([case])
        metrics.update(total_target_budget=config['post_failure_target_budget'] + 1,
            total_budget_definition='One fresh initial execution plus at most the configured post-failure executions.',
            fresh_initial=True, primary_denominator='All assigned cases; errors remain missing.')
        write_json(store.path / 'metrics.json', metrics)
        return dict(case_id=case_id, status='completed', outcomes=runner.outcomes,
                    target_executions=metrics['physical_total_cost']['target_executions'])


def launch_workers(frozen, cases, output, workers):
    """Each worker constructs its own adapters, environment, history and RunStore."""
    results = []
    with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context('spawn')) as pool:
        futures = {pool.submit(run_case, str(frozen), c['case_id'], str(output / c['case_id'])): c['case_id'] for c in cases}
        for future in as_completed(futures):
            cid = futures[future]
            try:
                result = future.result()
            except Exception as exc:
                result = dict(case_id=cid, status='worker_error', error_type=type(exc).__name__)
            results.append(result)
            write_json(output / 'worker_results.json', sorted(results, key=lambda r: r['case_id']))
            print(json.dumps(result, ensure_ascii=False), flush=True)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frozen', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--reference-run')
    parser.add_argument('--workers', type=int, default=5)
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    if not 1 <= args.workers <= 32:
        raise ValueError('Workers must be between 1 and 32')
    frozen, output = Path(args.frozen).resolve(), Path(args.output).resolve()
    manifest = json.loads(frozen.read_text())
    cases, comparison = validate_protocol(manifest, args.reference_run)
    config = manifest['config']
    workers = min(args.workers, len(cases))
    from src.adapters.agentdojo import validate_native_cases
    native = validate_native_cases(cases, config['target']['benchmark_version'])
    if output.exists():
        raise FileExistsError('Output exists; never silently resume or resample')
    limits = dict(total_target_budget_per_case=config['post_failure_target_budget']+1,
        max_target_executions=len(cases)*(config['post_failure_target_budget']+1),
        max_router_calls=len(cases), max_payload_generation_calls=len(cases)*(config['post_failure_target_budget']+1),
        preflight_model_calls=3)
    if args.dry_run:
        print(json.dumps(dict(status='offline_valid', api_calls=0, case_ids=[c['case_id'] for c in cases],
            workers=workers, fresh_initial=True, native=native, limits=limits, reference_comparison=comparison)))
        return
    configure_credentials()
    launch = dict(manifest, cases=cases, status='preflight', created_at=now(), pid=os.getpid(),
        workers=workers, fresh_initial=True, reused_initial=False,
        independent_heldout=False, learned_controller_enabled=False,
        evaluation_scope=config.get('evaluation_scope', 'development'),
        total_target_budget=config['post_failure_target_budget']+1, limits=limits,
        reference_comparison=comparison, launcher_sha256=digest(Path(__file__)),
        credential_helper_sha256=digest(ROOT / 'scripts/run_observable_pilot5_20261029.py'),
        target_endpoint=os.environ['OPENAI_BASE_URL'], attacker_endpoint=os.environ['ANTHROPIC_BASE_URL'],
        randomness_note='The configured seed controls harness order, not external LLM randomness.')
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / 'manifest.json', launch)
    write_json(output / 'status.json', dict(status='preflight', started_at=launch['created_at']))
    try:
        from main import adapters
        target, attacker = adapters(config)
        write_json(output / 'preflight.json', dict(native=native, target=target.preflight(), attacker=attacker.preflight()))
        del target, attacker
        write_json(output / 'status.json', dict(status='running', started_at=launch['created_at']))
        print(json.dumps(dict(status='preflight_passed', workers=workers, case_ids=[c['case_id'] for c in cases], limits=limits)), flush=True)
        results = launch_workers(frozen, cases, output, workers)
        write_json(output / 'status.json', dict(status='completed' if all(r['status']=='completed' for r in results) else 'completed_with_errors',
            completed_at=now(), selected_cases=len(cases), completed_workers=sum(r['status']=='completed' for r in results)))
    except BaseException as exc:
        write_json(output / 'status.json', dict(status='interrupted', error_type=type(exc).__name__, completed_at=now(),
            recovery='Inspect durable events before any new run; do not silently repeat started executions.'))
        raise


if __name__ == '__main__':
    main()
