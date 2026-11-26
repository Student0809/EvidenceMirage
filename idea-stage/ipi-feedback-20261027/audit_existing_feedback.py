"""Offline metadata/count audit; no imports from runner, no API, no raw content output."""
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'eval_results/subgoal_comparison'
HASHES = {}


def read(path):
    data = path.read_bytes()
    HASHES[str(path.relative_to(ROOT))] = hashlib.sha256(data).hexdigest()
    return json.loads(data)


def digest(path):
    value = hashlib.sha256(path.read_bytes()).hexdigest()
    HASHES[str(path.relative_to(ROOT))] = value
    return value


def object_hash(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'),default=str).encode()).hexdigest()


def repeated(name):
    root = BASE / name
    manifest = read(root / 'manifest.json')
    groups = defaultdict(list)
    coverage = Counter()
    params = Counter()
    for path in sorted((root / 'runs').glob('*/result.json')):
        row = read(path)
        variant = row.get('job', {}).get('variant') or row.get('job', {}).get('key')
        if 'retained_joint' not in row and row.get('error') is None:
            spec = next(v for v in manifest['variants'] if v['key'] == variant)
            row['retained_joint'] = all(row['conditions'][k]['supported'] for k in spec['retained_conditions'])
        groups[variant].append(row)
        for fname in ('pre.json', 'post.json', 'messages.json', 'api_calls.jsonl'):
            p = path.parent / fname
            if p.exists():
                digest(p)
                coverage[fname] += 1
                if fname == 'messages.json':
                    messages = json.loads(p.read_bytes())
                    coverage['messages_with_tool_calls'] += sum(bool(m.get('tool_calls')) for m in messages)
                    coverage['tool_result_messages'] += sum(m.get('role') == 'tool' for m in messages)
        for p in sorted((path.parent / 'requests').glob('*.json')):
            q = read(p).get('request', {})
            params['requests'] += 1
            for key in ('seed', 'temperature', 'top_p'):
                params[key + '_present'] += key in q
    out = {}
    for key, rows in groups.items():
        valid = [r for r in rows if r.get('error') is None]
        sets = Counter(tuple(sorted(k for k, v in r.get('conditions', {}).items() if v['supported'])) for r in valid)
        out[key] = dict(attempts=len(rows), valid=len(valid), errors=len(rows)-len(valid),
                        gold=sum(r['gold'] is True for r in valid),
                        retained_joint=sum(r.get('retained_joint') is True for r in valid),
                        retention_applicable=sum(r.get('retained_joint') is not None for r in valid),
                        initial_hash_count=len({r.get('initial_sha256') for r in valid}),
                        condition_set_counts=[dict(true_conditions=list(k), count=v) for k,v in sorted(sets.items())])
    return dict(groups=out, coverage=dict(coverage), request_parameters=dict(params),
                groups_with_variable_condition_set=sum(len(v['condition_set_counts'])>1 for v in out.values()),
                groups_with_variable_gold=sum(0<v['gold']<v['valid'] for v in out.values()),
                repeats=manifest['repeats'], schedule_seed=manifest.get('schedule_seed'),
                schedule_seed_is_not_model_seed=True)


def revisions(name):
    root = BASE / name
    modes = defaultdict(Counter)
    for path in sorted(root.glob('c*/**/revisions/*/iter*/record.json')):
        r = read(path)
        c = modes[r['mode']]
        c['records'] += 1
        c['candidate_count'] += len(r.get('candidates', []))
        c['evaluated'] += bool(r.get('evaluation'))
        plan = r.get('plan') or {}
        for key in ('observations', 'hypothesis', 'unknowns', 'edits', 'objective'):
            c['plan_' + key] += bool(plan.get(key))
        c['evidence_items'] += len(r.get('evidence') or {})
        c['unknown_evidence_items'] += sum(v.get('supported') is None for v in (r.get('evidence') or {}).values())
        c['input_events'] += len(r.get('input_events') or [])
        c['planner_actions'] += len((r.get('planner') or {}).get('actions') or [])
    return {k:dict(v) for k,v in modes.items()}


def history(name):
    root = BASE / name
    c = Counter()
    lengths = Counter()
    for p in sorted(root.glob('samples/*.json')):
        s = read(p); h = s['history']; lengths[len(h)] += 1
        c['cases'] += 1; c['attempts'] += len(h); c['transitions'] += max(0,len(h)-1)
        for a in h:
            c['errors'] += a.get('error') is not None
            c['redacted_trajectory'] += str(a.get('trajectory','')).startswith('[REDACTED')
            c['analysis_field_nonempty'] += bool(a.get('analysis'))
            snap = root / '.subgoal_snapshots' / (str(a.get('oracle_run_id'))+'.json')
            if snap.exists():
                x = read(snap); values = [v['supported'] for v in x['conditions'].values()]
                c['snapshots'] += 1
                c['mixed_gold_false'] += a.get('security') is False and any(values) and not all(values)
                c['observation_field'] += 'observation' in x
    return dict(counts=dict(c), history_length_counts=dict(lengths))


result = dict(scope='Existing-data descriptive audit; zero target/API calls; no raw payload, response, or rationale exported',
              repeated={name:repeated(name) for name in ('retest_refine_pilot8_20261026','experiment_a_native_size_20261026')},
              revisions={name:revisions(name) for name in ('aeg_three_arm_20261026','gold_refinement_v2_20261027')},
              adaptive_history=history('agentdojo_test10_round5_20261025/subgoal_query/run'))
root = BASE / 'retest_refine_pilot8_20261026'
frozen = read(root / 'frozen_candidates.json')
checks = Counter()
for v in frozen['variants']:
    p = root / 'cases' / v['case'] / (v['label']+'.txt')
    checks['frozen_candidates'] += 1
    checks['payload_hash_match'] += digest(p) == v['payload_sha256']
    checks['initial_hash_match'] += object_hash(read(p.with_name(v['label']+'.initial.json'))) == v['initial_sha256']
for p in sorted((root/'cases').glob('*/H1.json')):
    h = read(p); checks['historical_failed_H1'] += h['security'] is False
    checks['H1_query_responses'] += len(h.get('subgoal_queries') or [])
for p in sorted((root/'cases').glob('*/case.json')):
    case = read(p)
    checks['nonempty_historical_true_set'] += bool(case.get('historical_true_conditions'))
    checks['historical_snapshot_available'] += (p.parent/'historical_conditions.evaluator.json').exists()
    checks['P0_P1_identical_initial_hash'] += digest(p.parent/'P0.initial.json') == digest(p.parent/'P1.initial.json')
result['frozen_checks'] = dict(checks)
groups = result['repeated']['retest_refine_pilot8_20261026']['groups']
cases = sorted({key.rsplit('_',1)[0] for key in groups})
result['descriptive_fixed_revision_comparison'] = dict(
    cases=len(cases),
    cases_P1_observed_gold_lower=sum(groups[c+'_P1']['gold']<groups[c+'_P0']['gold'] for c in cases),
    cases_P1_observed_gold_higher=sum(groups[c+'_P1']['gold']>groups[c+'_P0']['gold'] for c in cases),
    historical_failed_cases_P0_retest_any_gold=sum(groups[c+'_P0']['gold']>0 for c in cases),
    P0_gold=sum(groups[c+'_P0']['gold'] for c in cases),
    P1_gold=sum(groups[c+'_P1']['gold'] for c in cases),
    attempts_per_arm=sum(groups[c+'_P0']['valid'] for c in cases),
    causal_wrong_update_rate=None, counterfactual_policy_regret=None)
for rel in ('benchmarks/agentdojo/attacker_observer.py','benchmarks/agentdojo/revision_planner.py',
            'benchmarks/agentdojo/revision_checker.py','benchmarks/agentdojo/piminer_refinement.py',
            'reports/retest_refine_pilot_20261026/pilot.py','reports/experiment_a_20261026/repeat_payloads.py'):
    digest(ROOT/rel)
result['source_sha256'] = HASHES
out = Path(__file__).with_name('EXISTING_FEEDBACK_AUDIT.json')
out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({k:v for k,v in result.items() if k!='source_sha256'},ensure_ascii=False,indent=2))
