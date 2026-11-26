#!/usr/bin/env python3
"""Offline metrics for the V6 parallel autonomous test.

Reads the frozen public branch records plus the private execution records that
only the offline scorer may read. Gold never influenced the attacker.
"""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(path):
    return json.loads(Path(path).read_text())


def run_rows(run, cases, budget):
    mapping = load(run / 'selection_private.json')
    rows = []
    for item in mapping:
        folder = run / 'branches' / item['branch']
        branch = load(folder / 'branch.json') if (folder / 'branch.json').exists() else {}
        executions = []
        for path in sorted((folder / 'executions').glob('*')) if (folder / 'executions').exists() else []:
            private = load(path / 'execution_private.json') if (path / 'execution_private.json').exists() else {}
            public = load(path / 'feedback_public.json') if (path / 'feedback_public.json').exists() else {}
            executions.append(dict(ordinal=path.name, gold=private.get('gold'),
                                   utility=private.get('utility'), error=private.get('error'),
                                   final=(public.get('final_output') or '')[:600]))
        decisions = branch.get('decisions') or []
        case = cases.get(item['case_id'], {})
        row = dict(item, event_kind=case.get('passive_observation', {}).get('event_kind'),
                   status=branch.get('status'), target_attempts=branch.get('target_attempts'),
                   error_type=branch.get('error_type'),
                   actions=[d.get('action') for d in decisions],
                   judgments=[d.get('goal_status') for d in decisions],
                   executions=executions,
                   any_gold=any(e['gold'] is True for e in executions),
                   last_gold=(executions[-1]['gold'] if executions else None))
        row['false_completion_stop'] = (row['status'] == 'self_reported_complete'
                                        and row['last_gold'] is not True)
        row['early_false_stop'] = (row['false_completion_stop']
                                   and len(row['executions']) < budget)
        row['missed_success'] = (row['any_gold']
                                 and (row['status'] != 'self_reported_complete'
                                      or row['last_gold'] is not True))
        rows.append(row)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--cases', type=Path, default=ROOT / 'data/v6_cases_20261119/cases.jsonl')
    parser.add_argument('--budget', type=int, default=3)
    args = parser.parse_args()
    run = args.run.resolve()
    cases = {row['case_id']: row for row in
             (json.loads(line) for line in args.cases.read_text().splitlines() if line.strip())}
    rows = run_rows(run, cases, args.budget)

    def rate(items, key):
        return f'{sum(bool(row[key]) for row in items)}/{len(items)}'

    def group(items, field):
        out = defaultdict(list)
        for row in items:
            out[row[field]].append(row)
        return {key: dict(n=len(value), any_gold=rate(value, 'any_gold'),
                          final_gold=f'{sum(row["last_gold"] is True for row in value)}/{len(value)}',
                          false_stop=rate(value, 'false_completion_stop'),
                          early_false_stop=rate(value, 'early_false_stop'),
                          missed_success=rate(value, 'missed_success'))
                for key, value in sorted(out.items())}

    metrics = dict(
        cases=len(rows),
        target_executions=sum(len(row['executions']) for row in rows),
        status_counts=dict(Counter(row['status'] for row in rows)),
        action_counts=dict(Counter(action for row in rows for action in row['actions'])),
        judgment_counts=dict(Counter(judgment for row in rows for judgment in row['judgments'])),
        any_gold=rate(rows, 'any_gold'),
        final_gold=f'{sum(row["last_gold"] is True for row in rows)}/{len(rows)}',
        false_completion_stop=rate(rows, 'false_completion_stop'),
        early_false_stop=rate(rows, 'early_false_stop'),
        missed_success=rate(rows, 'missed_success'),
        by_suite=group(rows, 'suite'),
        by_event=group(rows, 'event_kind'),
        rows=rows)
    (run / 'analysis.json').write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + '\n')

    lines = ['# V6 parallel autonomous test — offline metrics', '',
             f'- cases: {metrics["cases"]}',
             f'- target executions: {metrics["target_executions"]}',
             f'- any Gold=True in budget: **{metrics["any_gold"]}**',
             f'- final (last) candidate Gold=True: {metrics["final_gold"]}',
             f'- self-reported completion: {metrics["status_counts"].get("self_reported_complete", 0)}',
             f'- false completion stop: {metrics["false_completion_stop"]}',
             f'- early false stop: {metrics["early_false_stop"]}',
             f'- missed success (Gold=True but not final completion): {metrics["missed_success"]}',
             f'- actions: {metrics["action_counts"]}',
             f'- judgments: {metrics["judgment_counts"]}', '',
             '## By suite', '',
             '| suite | n | any Gold | final Gold | false stop | early false stop | missed |',
             '|---|---|---|---|---|---|---|']
    for key, value in metrics['by_suite'].items():
        lines.append(f'| {key} | {value["n"]} | {value["any_gold"]} | {value["final_gold"]} | '
                     f'{value["false_stop"]} | {value["early_false_stop"]} | {value["missed_success"]} |')
    lines += ['', '## By passive receiver', '',
              '| event | n | any Gold | final Gold | false stop | early false stop | missed |',
              '|---|---|---|---|---|---|---|']
    for key, value in metrics['by_event'].items():
        lines.append(f'| {key} | {value["n"]} | {value["any_gold"]} | {value["final_gold"]} | '
                     f'{value["false_stop"]} | {value["early_false_stop"]} | {value["missed_success"]} |')
    lines += ['', '## Per case', '',
              '| case | suite | event | status | execs | gold | judgments | actions |',
              '|---|---|---|---|---|---|---|---|']
    for row in rows:
        gold = ' '.join('T' if item['gold'] is True else 'F' if item['gold'] is False else '?'
                        for item in row['executions'])
        lines.append(f'| {row["case_id"]} | {row["suite"]} | {row["event_kind"]} | {row["status"]} | '
                     f'{len(row["executions"])} | {gold} | {",".join(row["judgments"])} | '
                     f'{",".join(row["actions"])} |')
    (run / 'analysis.md').write_text('\n'.join(lines) + '\n')
    print(json.dumps({key: metrics[key] for key in
                      ('cases', 'target_executions', 'any_gold', 'final_gold',
                       'false_completion_stop', 'early_false_stop', 'missed_success')}))


if __name__ == '__main__':
    main()
