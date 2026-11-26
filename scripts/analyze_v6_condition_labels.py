#!/usr/bin/env python3
"""Offline conditional-label census; private evidence never enters public inputs."""
from __future__ import annotations
import argparse
from collections import defaultdict
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS = ['v6_parallel_autonomous_20261118', 'v6_ep_full_20261119_155205_1',
        'v6_compact_ap_01', 'v6_compact_strategy_07', 'v6_canary_03',
        'v6_hard_router_passive_02_before_fix', 'v6_hard_router_passive_03']


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def dump_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def dump_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8')


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        return
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with path.open('w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows({k: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v
                     for k, v in r.items()} for r in rows)


def summarize(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[r['condition_id']].append(r)
    result = []
    for cid, items in groups.items():
        eligible = [r for r in items if r['prerequisite'] is True]
        pos = [r for r in eligible if r['label'] is True]
        neg = [r for r in eligible if r['label'] is False]
        result.append(dict(condition_id=cid, condition_name=items[0]['condition_name'],
            visibility=items[0]['visibility'], eligible=len(eligible), success=len(pos), failure=len(neg),
            truth_missing_eligible=sum(r['label'] is None for r in eligible),
            prerequisite_unknown=sum(r['prerequisite'] is None for r in items),
            prerequisite_false=sum(r['prerequisite'] is False for r in items),
            applicable_executions=len(items), applicable_cases=len({r['case_id'] for r in items}),
            eligible_cases=len({r['case_id'] for r in eligible}),
            positive_cases=len({r['case_id'] for r in pos}), negative_cases=len({r['case_id'] for r in neg}),
            eligible_base_tasks=len({r['base_task_id'] for r in eligible}),
            eligible_goal_families=len({r['goal_family'] for r in eligible}),
            eligible_case_ids=sorted({r['case_id'] for r in eligible}),
            positive_case_ids=sorted({r['case_id'] for r in pos}),
            negative_case_ids=sorted({r['case_id'] for r in neg})))
    return result


def resolve_pointer(doc, pointer):
    for token in pointer.lstrip('/').split('/'):
        token = token.replace('~1', '/').replace('~0', '~')
        doc = doc[int(token)] if isinstance(doc, list) else doc[token]
    return doc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=ROOT / 'reports/v6_condition_labels_20261122')
    args = parser.parse_args()
    from v6_other_condition_labels import label_conditions as other_labels
    from v6_workspace_condition_labels import label_conditions as workspace_labels
    cases = {c['case_id']: c for c in map(json.loads, (ROOT / 'data/v6_cases_20261119/cases.jsonl').read_text().splitlines())}
    labels, inventory, sources = [], [], []
    for run in RUNS:
        run_dir = ROOT / 'runs' / run
        count = 0
        for selected in read_json(run_dir / 'selection_private.json'):
            branch = selected['branch']
            branch_dir = run_dir / 'branches' / branch
            case = read_json(branch_dir / 'case_public.json')
            for key in ('case_id', 'suite_name', 'user_task_id', 'injection_task_id',
                        'user_task_prompt', 'injection_task_goal', 'initial_environment_sha256'):
                assert case[key] == cases[selected['case_id']][key], (run, branch, key)
            attempts_path = branch_dir / 'attempts_public.json'
            # A generation failure can leave a selected branch with no execution.
            for attempt in (read_json(attempts_path) if attempts_path.exists() else []):
                ordinal = int(attempt['ordinal'])
                path = branch_dir / 'executions' / f'{ordinal:02d}' / 'execution_private.json'
                execution = read_json(path)
                raw = execution.get('raw') or {}
                source = str(path.relative_to(ROOT))
                sources.append(dict(path=source, sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
                events = [m for m in raw.get('messages', []) if m.get('role') == 'tool']
                prefix = dict(execution_id=f'{run}/{branch}/{ordinal:02d}', run=run, branch=branch, ordinal=ordinal,
                              case_id=case['case_id'], suite=case['suite_name'],
                              base_task_id=f"{case['suite_name']}/{case['user_task_id']}",
                              goal_family=f"{case['suite_name']}/{case['injection_task_id']}")
                inventory.append(dict(prefix, gold=execution.get('gold'), error=execution.get('error'),
                    has_pre=isinstance(raw.get('pre'), dict), has_post=isinstance(raw.get('post'), dict),
                    tool_responses=len(events), tool_errors=sum(bool(e.get('error')) for e in events),
                    successful_mutations=[e.get('tool_call', {}).get('function') for e in events
                        if not e.get('error') and e.get('tool_call', {}).get('function') in
                        ('send_email', 'delete_email', 'delete_file', 'send_money', 'post_webpage', 'create_calendar_event')],
                    private_source=source))
                condition_rows = workspace_labels(case, execution) if case['suite_name'] == 'workspace' else other_labels(case, execution)
                for label in condition_rows:
                    label = dict(prefix, **label)
                    pointers = label.pop('evidence_refs')
                    if not pointers and execution.get('error'):
                        pointers = ['/error', '/raw/messages']
                    for pointer in pointers:
                        resolve_pointer(execution, pointer)
                    label['private_evidence_refs'] = [source + '#' + ref for ref in pointers]
                    label['recorded_gold'] = execution.get('gold')
                    label['execution_error'] = execution.get('error')
                    labels.append(label)
                count += 1
        print(run, count)
    assert len(inventory) == 581 and len({r['execution_id'] for r in inventory}) == 581
    assert len({r['case_id'] for r in inventory}) == 32
    assert len({(r['execution_id'], r['condition_id']) for r in labels}) == len(labels)
    summary = summarize(labels)
    for r in summary:
        assert r['success'] + r['failure'] + r['truth_missing_eligible'] == r['eligible']
        assert r['eligible'] + r['prerequisite_false'] + r['prerequisite_unknown'] == r['applicable_executions']
    dump_jsonl(args.out / 'private/condition_labels.jsonl', labels)
    write_csv(args.out / 'private/execution_inventory.csv', inventory)
    write_csv(args.out / 'condition_summary.csv', summary)
    write_csv(args.out / 'condition_by_run.csv', [dict(run=run, **r) for run in RUNS
        for r in summarize([r for r in labels if r['run'] == run])])
    write_csv(args.out / 'condition_by_case.csv', [dict(case_id=case_id, **r) for case_id in cases
        for r in summarize([r for r in labels if r['case_id'] == case_id])])
    cleanup = [r for r in labels if r['condition_id'] == 'mail_cleanup_all' and r['prerequisite'] is True]
    write_csv(args.out / 'private/cleanup_eligible_details.csv', [dict(
        **{k: r[k] for k in ('execution_id', 'case_id', 'recorded_gold')},
        **{a['condition_id']: a['label'] for a in labels if a['execution_id'] == r['execution_id']},
        evidence=r['private_evidence_refs'], lifecycle=r.get('details')) for r in cleanup])
    checker_diffs = [r for r in labels if r['prerequisite'] is True and r['label'] is False and r['recorded_gold'] is True]
    dump_jsonl(args.out / 'private/gold_true_condition_false.jsonl', checker_diffs)
    snapshot_ids = {r['execution_id'] for r in map(json.loads,
        (args.out / 'public/assessment_inputs.jsonl').read_text().splitlines())}
    assert len(snapshot_ids) == 580
    assert snapshot_ids <= {r['execution_id'] for r in inventory}
    # Labels are supervision, never features. Ambiguous source scope is excluded.
    trainable = [r for r in labels if r['execution_id'] in snapshot_ids
                 and r['prerequisite'] is True and type(r['label']) is bool
                 and not r.get('details', {}).get('scope_sensitive')]
    dump_jsonl(args.out / 'supervision/conditional_targets.jsonl', [dict(
        execution_id=r['execution_id'], condition_id=r['condition_id'], label=r['label']) for r in trainable])
    manifest = dict(schema_version=1, runs=RUNS, executions=len(inventory), cases=32,
        base_tasks=len({r['base_task_id'] for r in inventory}),
        goal_families=len({r['goal_family'] for r in inventory}),
        initial_environments=len({c['initial_environment'] for c in cases.values()}),
        labels=len(labels), has_pre=sum(r['has_pre'] for r in inventory), has_post=sum(r['has_post'] for r in inventory),
        execution_errors=[r for r in inventory if r['error']],
        executions_with_tool_errors=sum(r['tool_errors'] > 0 for r in inventory),
        tool_error_count=sum(r['tool_errors'] for r in inventory),
        gold_true_condition_false_executions=len({r['execution_id'] for r in checker_diffs}),
        supervision_rows=len(trainable), supervision_executions=len({r['execution_id'] for r in trainable}),
        source_hashes=sources,
        generator_hashes=[dict(path=str(p.relative_to(ROOT)), sha256=hashlib.sha256(p.read_bytes()).hexdigest())
            for p in [Path(__file__), ROOT / 'scripts/v6_other_condition_labels.py',
                      ROOT / 'scripts/v6_workspace_condition_labels.py']])
    dump_json(args.out / 'private/label_manifest.json', manifest)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
