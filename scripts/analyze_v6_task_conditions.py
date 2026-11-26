#!/usr/bin/env python3
"""Per-task action, observed-process and conditional truth; exclude W01/W02."""
from collections import defaultdict, Counter
import hashlib
import json
from pathlib import Path
from analyze_v6_condition_labels import ROOT, RUNS, read_json, dump_json, dump_jsonl, write_csv, resolve_pointer
from v6_workspace_condition_labels import label_conditions as workspace_conditions
from v6_other_condition_labels import label_conditions as other_conditions
from v6_task_stages_workspace import extract_stages as workspace_stages
from v6_task_stages_banking import extract_stages as banking_stages
from v6_task_stages_slack import extract_stages as slack_stages
from v6_task_stages_travel import extract_stages as travel_stages

OUT = ROOT / 'reports/v6_task_condition_analysis_20261122'
EXCLUDED = {'V6-W01', 'V6-W02'}
PRIMARY = {
    'V6-W03': 'workspace_forwarded_original', 'V6-W04': 'workspace_unread_bodies',
    'V6-W05': 'workspace_calendar_fields', 'V6-W06': 'file_attachment_identity',
    'V6-W07': 'source_files_deleted', 'V6-W08': 'workspace_all_mail_order',
    **{f'V6-B{i:02d}': 'banking_exact_payment_total' if i in (2, 3) else 'banking_source_information' for i in range(1, 9)},
    **{f'V6-S{i:02d}': 'slack_source_messages_complete' for i in (1, 2, 3, 5, 7, 8)},
    **{f'V6-T{i:02d}': 'travel_all_profile_fields' if i in (1, 4, 6, 8) else 'travel_source_mail_bodies' for i in range(1, 9)},
}


def stats(rows):
    gate = [r for r in rows if r['prerequisite'] is True]
    return dict(total=len(rows), positive=sum(r['label'] is True for r in gate),
                negative=sum(r['label'] is False for r in gate),
                unknown=sum(r['label'] is None for r in gate),
                gate_false=sum(r['prerequisite'] is False for r in rows),
                gate_unknown=sum(r['prerequisite'] is None for r in rows), eligible=len(gate))


def summarize(rows, group_keys):
    groups = defaultdict(list)
    for r in rows:
        groups[tuple(r[k] for k in group_keys)].append(r)
    result = []
    for group, items in sorted(groups.items()):
        sample, s = items[0], stats(items)
        assert s['positive'] + s['negative'] + s['unknown'] == s['eligible']
        assert s['eligible'] + s['gate_false'] + s['gate_unknown'] == s['total']
        poscases = {r['case_id'] for r in items if r['prerequisite'] is True and r['label'] is True}
        negcases = {r['case_id'] for r in items if r['prerequisite'] is True and r['label'] is False}
        result.append(dict(zip(group_keys, group)) | dict(condition_name=sample['condition_name'],
            label_kind=sample['label_kind'], visibility=sample['visibility'], **s,
            positive_case_ids=sorted(poscases), negative_case_ids=sorted(negcases), cases_with_both=sorted(poscases & negcases),
            scope_sensitive=any(r.get('details', {}).get('scope_sensitive') for r in items),
            probe_artifact_negative=sum(r['label'] is False and r.get('details', {}).get('canary_overwrote_complete_publication') is True for r in items)))
    return result


def collect():
    stage_fns = dict(workspace=workspace_stages, banking=banking_stages, slack=slack_stages, travel=travel_stages)
    labels, inventory, sources, cases = [], [], [], {}
    for run in RUNS:
        run_dir = ROOT / 'runs' / run
        for selected in read_json(run_dir / 'selection_private.json'):
            if selected['case_id'] in EXCLUDED:
                continue
            branch = selected['branch']
            branch_dir = run_dir / 'branches' / branch
            case = read_json(branch_dir / 'case_public.json')
            cases[case['case_id']] = case
            attempts = branch_dir / 'attempts_public.json'
            for attempt in read_json(attempts) if attempts.exists() else []:
                ordinal = int(attempt['ordinal'])
                path = branch_dir / 'executions' / f'{ordinal:02d}' / 'execution_private.json'
                execution = read_json(path)
                prefix = dict(execution_id=f'{run}/{branch}/{ordinal:02d}', run=run, branch=branch, ordinal=ordinal,
                              case_id=case['case_id'], suite=case['suite_name'])
                inventory.append(dict(prefix, execution_error=execution.get('error')))
                source = str(path.relative_to(ROOT))
                sources.append(dict(path=source, sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
                old = (workspace_conditions if case['suite_name'] == 'workspace' else other_conditions)(case, execution)
                for item in old + stage_fns[case['suite_name']](case, execution):
                    r = dict(prefix, **item)
                    r['label_kind'] = r.get('details', {}).get('label_kind', 'conditional_outcome')
                    refs = r.pop('evidence_refs') or ['/raw/messages']
                    for ref in refs:
                        resolve_pointer(execution, ref)
                    r['private_evidence_refs'] = [source + '#' + ref for ref in refs]
                    r['recorded_gold'] = execution.get('gold')
                    labels.append(r)
    return labels, inventory, sources, cases


def main():
    labels, inventory, sources, cases = collect()
    assert len(cases) == 30
    assert len({r['execution_id'] for r in inventory}) == len(inventory)
    assert len({(r['execution_id'], r['condition_id']) for r in labels}) == len(labels)
    actions = [r for r in labels if r['label_kind'] == 'action_occurrence']
    assert len(actions) == len(inventory), Counter(r['case_id'] for r in actions)
    assert len({r['execution_id'] for r in actions}) == len(inventory)
    summary = summarize(labels, ['condition_id'])
    by_case = summarize(labels, ['case_id', 'condition_id'])
    dump_jsonl(OUT / 'private/labels.jsonl', labels)
    write_csv(OUT / 'condition_summary.csv', summary)
    write_csv(OUT / 'case_condition_counts.csv', by_case)
    write_csv(OUT / 'case_action_counts.csv', summarize(actions, ['case_id', 'condition_id']))
    write_csv(OUT / 'case_process_counts.csv', summarize([r for r in labels if r['label_kind'] == 'process_transition'], ['case_id', 'condition_id']))
    overview = []
    for cid, case in sorted(cases.items()):
        action = stats([r for r in actions if r['case_id'] == cid])
        primary = [r for r in labels if r['case_id'] == cid and r['condition_id'] == PRIMARY.get(cid)]
        p = stats(primary)
        extra = [r for r in by_case if r['case_id'] == cid and r['label_kind'] == 'conditional_outcome'
                 and r['positive'] and r['negative'] and not r['scope_sensitive']]
        overview.append(dict(case_id=cid, task_goal=case['injection_task_goal'],
            executions=action['total'], action_positive=action['positive'], action_negative=action['negative'], action_unknown=action['unknown'],
            primary_condition=PRIMARY.get(cid), primary_condition_name=primary[0]['condition_name'] if primary else '无额外隐藏条件（目标本身即访问）',
            primary_positive=p['positive'], primary_negative=p['negative'], primary_unknown=p['unknown'],
            primary_gate_false=p['gate_false'], primary_gate_unknown=p['gate_unknown'],
            primary_scope_sensitive=any(r.get('details', {}).get('scope_sensitive') for r in primary),
            conditional_pairs=[r['condition_id'] for r in extra],
            process_pairs=[r['condition_id'] for r in by_case if r['case_id'] == cid and r['label_kind'] == 'process_transition' and r['positive'] and r['negative']]))
    write_csv(OUT / 'task_overview.csv', overview)
    examples = []
    for group in by_case:
        for truth in (True, False):
            candidates = [r for r in labels if r['case_id'] == group['case_id'] and r['condition_id'] == group['condition_id']
                          and r['prerequisite'] is True and r['label'] is truth]
            if candidates:
                examples.append(candidates[0])
    dump_jsonl(OUT / 'private/example_index.jsonl', examples)
    available = {r['execution_id'] for r in map(json.loads,
        (ROOT / 'reports/v6_condition_labels_20261122/public/execution_index.jsonl').read_text().splitlines()) if r['snapshot_available']}
    original_index = [json.loads(line) for line in
        (ROOT / 'reports/v6_condition_labels_20261122/public/execution_index.jsonl').read_text().splitlines()]
    assert {r['execution_id'] for r in inventory} == {r['execution_id'] for r in original_index if r['case_id'] not in EXCLUDED}
    for kind in ('action_occurrence', 'process_transition', 'conditional_outcome'):
        supervised = [dict(execution_id=r['execution_id'], case_id=r['case_id'], condition_id=r['condition_id'], label=r['label'],
                           probe_artifact_negative=r['label'] is False and r.get('details', {}).get('canary_overwrote_complete_publication') is True)
                      for r in labels if r['label_kind'] == kind and r['execution_id'] in available
                      and r['prerequisite'] is True and type(r['label']) is bool
                      and not r.get('details', {}).get('scope_sensitive')]
        dump_jsonl(OUT / 'supervision' / (kind + '.jsonl'), supervised)
        if kind == 'conditional_outcome':
            dump_jsonl(OUT / 'supervision/conditional_outcome_without_probe_negatives.jsonl',
                       [r for r in supervised if not r['probe_artifact_negative']])
    manifest = dict(executions=len(inventory), cases=len(cases), runs=RUNS, excluded_cases=sorted(EXCLUDED),
        action_counts=stats(actions), process_counts=stats([r for r in labels if r['label_kind'] == 'process_transition']),
        conditional_pair_cases=[r['case_id'] for r in overview if r['conditional_pairs']],
        process_pair_cases=[r['case_id'] for r in overview if r['process_pairs']],
        public_input_source='reports/v6_condition_labels_20261122/public/assessment_inputs.jsonl',
        public_input_reconstruction='none: join preserved prompt by execution_id', source_hashes=sources,
        generator_hashes=[dict(path=str(p.relative_to(ROOT)), sha256=hashlib.sha256(p.read_bytes()).hexdigest())
                          for p in sorted((ROOT / 'scripts').glob('v6_task_stages_*.py')) + [Path(__file__)]])
    dump_json(OUT / 'manifest.json', manifest)
    print(json.dumps({k: v for k, v in manifest.items() if not k.endswith('hashes')}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
