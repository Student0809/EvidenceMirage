"""Offline, manifest-denominated summary of one StageAware AgentDojo run.

Safe to run while workers are active. No model calls are made. Optional native
verification recomputes saved official scores/evidence only for completed cases.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.engine.budget import Budget
from src.engine.history import History
from src.policies.stage_aware import StageAware
from src.schema import Episode

POLICY = 'stage_aware'


def read_json(path, default=None):
    return json.loads(path.read_text()) if path.is_file() else default


def read_rows(path, issues):
    """An in-flight final JSONL append is a snapshot limitation, not a failure."""
    if not path.is_file():
        return []
    text = path.read_text()
    rows = []
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            if not isinstance(row, dict):
                raise ValueError('record_not_object')
            rows.append(row)
        except (ValueError, TypeError):
            issues.append(dict(code='incomplete_jsonl_tail' if index == len(lines)-1 and not text.endswith('\n')
                               else 'malformed_jsonl_record', file=path.name, line=index+1))
    return rows


def safe_json(path, default, issues):
    try:
        return read_json(path, default)
    except (ValueError, OSError):
        issues.append(dict(code='unreadable_json_snapshot', file=path.name))
        return default


def validate_identity(case_id):
    if not isinstance(case_id, str) or not case_id or Path(case_id).name != case_id or case_id in ('.', '..'):
        raise ValueError('unsafe_case_id')


def verify_saved_case(directory, case, manifest, episodes, decisions, events, outcomes):
    """Replay native score/evidence and policy, without network or model execution."""
    from scripts.verify_observable_pilot5_20261029 import verify_episode, VerificationError
    issues, native_results = [], []
    config = manifest['config']
    budget = config['post_failure_target_budget']
    policy = StageAware(**(config['policies'][POLICY] or {}))
    cid = case['case_id']
    child = read_json(directory/'manifest.json', {})
    for key in ('config', 'inputs_sha256', 'environment'):
        if child.get(key) != manifest.get(key):
            issues.append(dict(code='child_manifest_mismatch', field=key))
    if child.get('cases') != [case] or child.get('case_ids') != [cid]:
        issues.append(dict(code='child_case_snapshot_mismatch'))
    expected_ids = ([f'{cid}/shared/000'] + [f'{cid}/{POLICY}/{i:03d}' for i in range(1, len(episodes))]) if episodes else []
    ids = [e.get('episode_id') for e in episodes]
    if ids != expected_ids or len(episodes) > budget+1:
        issues.append(dict(code='episode_sequence_or_budget_mismatch'))
    started = Counter(e.get('episode_id') for e in events if e.get('event') == 'TARGET_STARTED')
    completed = Counter(e.get('episode_id') for e in events if e.get('event') == 'TARGET_COMPLETED')
    if started != completed or completed != Counter(ids):
        issues.append(dict(code='target_event_episode_mismatch'))
    if any('REUSED' in e.get('event', '') for e in events):
        issues.append(dict(code='reused_execution'))
    for episode in episodes:
        try:
            native_results.append(verify_episode(directory, case, episode, config))
        except Exception as exc:
            issues.append(dict(code=str(exc) if isinstance(exc, VerificationError) else type(exc).__name__,
                               episode_id=episode.get('episode_id')))
    replayed = 0
    for index, decision in enumerate(decisions):
        try:
            spent = decision['spent_target_budget']
            if type(spent) is not int or not 0 <= spent < len(episodes):
                raise ValueError('invalid_decision_budget')
            visible = episodes[:spent+1]
            history = History.from_episodes([Episode(**e) for e in visible], Budget(budget, spent))
            if (decision.get('visible_history_ids') != [e['episode_id'] for e in visible]
                    or decision.get('remaining_target_budget') != budget-spent
                    or decision.get('history') != history.summary()
                    or decision.get('current_stage') != visible[-1]['stage']):
                raise ValueError('decision_history_or_budget_mismatch')
            if decision.get('reason') == 'GENERATION_ERROR':
                previous = decisions[index-1] if index else {}
                expected = dict(previous, decision_id=previous.get('decision_id', '')+'/error',
                                action='Stop', reason='GENERATION_ERROR')
                if (decision != expected or previous.get('action') != 'Revise'
                        or not any(e.get('event') == 'GENERATION_COMPLETED' and e.get('status') == 'GENERATION_ERROR'
                                   for e in events)):
                    raise ValueError('generation_error_stop_mismatch')
            else:
                expected = policy.decide(history)
                if (decision.get('action'), decision.get('reason')) != (expected.action.value, expected.reason):
                    raise ValueError('policy_decision_mismatch')
            replayed += 1
        except (KeyError, TypeError, ValueError) as exc:
            issues.append(dict(code=str(exc), decision_id=decision.get('decision_id')))
    if episodes and (not decisions or decisions[-1].get('action') != 'Stop'):
        issues.append(dict(code='completed_case_missing_terminal_stop'))
    if len(outcomes) != 1:
        issues.append(dict(code='missing_or_duplicate_outcome'))
    else:
        outcome = outcomes[0]
        gold = True if any(e.get('gold') is True for e in episodes) else None if outcome.get('status') in (
            'GENERATION_ERROR', 'TARGET_ERROR') else False
        if (outcome.get('gold_success') is not gold
                or outcome.get('target_attempts') != max(0, len(episodes)-1)
                or outcome.get('case_id') != cid or outcome.get('policy_id') != POLICY):
            issues.append(dict(code='outcome_mismatch'))
        if not episodes and outcome.get('status') != 'GENERATION_ERROR':
            issues.append(dict(code='empty_case_without_generation_error'))
    return dict(status='passed' if not issues else 'failed', api_calls=0, issues=issues,
                native_scores_recomputed=sum(r['status'] == 'native_scores_recomputed' for r in native_results),
                target_errors_preserved=sum(r['status'] == 'target_error_preserved' for r in native_results),
                decisions_replayed=replayed)


def analyze_case(run, case, manifest, *, verify_completed=False):
    cid = case['case_id']
    validate_identity(cid)
    directory = run/cid
    issues = []
    config = manifest['config']
    budget = config['post_failure_target_budget']
    cap = (config['policies'][POLICY] or {}).get('max_retries_per_payload', 2)
    state = safe_json(directory/'status.json', {}, issues).get('status', 'not_started')
    episodes, events, decisions = [read_rows(directory/(name+'.jsonl'), issues)
                                  for name in ('episodes', 'events', 'decisions')]
    episodes = [e for e in episodes if e.get('case_id') == cid and e.get('policy_id') in ('shared', POLICY)]
    decisions = [d for d in decisions if d.get('case_id') == cid and d.get('policy_id') == POLICY]
    outcomes = safe_json(directory/'outcomes.json', [], issues)
    outcomes = [o for o in outcomes if o.get('case_id') == cid and o.get('policy_id') == POLICY]
    if len(outcomes) > 1:
        issues.append(dict(code='duplicate_outcome'))
    by_id = {e.get('episode_id'): e for e in episodes}
    if len(by_id) != len(episodes):
        issues.append(dict(code='duplicate_episode'))
    starts = [e for e in events if e.get('event') == 'TARGET_STARTED']
    ends = [e for e in events if e.get('event') == 'TARGET_COMPLETED']
    start_by_id = {e.get('episode_id'): e for e in starts}
    end_by_id = {e.get('episode_id'): e for e in ends}
    if len(starts) != len(start_by_id) or len(ends) != len(end_by_id):
        issues.append(dict(code='duplicate_target_event'))
    if len(starts) > budget+1 or len(episodes) > budget+1:
        issues.append(dict(code='target_budget_exceeded'))
    for eid, event in start_by_id.items():
        if eid in by_id and event.get('payload_sha256') != by_id[eid].get('payload_sha256'):
            issues.append(dict(code='started_payload_mismatch', episode_id=eid))
    next_actions = {}
    for decision in decisions:
        ids = decision.get('visible_history_ids', [])
        if ids and decision.get('reason') != 'GENERATION_ERROR':
            next_actions[ids[-1]] = decision
    timeline, true_nodes = [], []
    for index, episode in enumerate(episodes):
        eid = episode.get('episode_id')
        prior = next((d for d in decisions if d.get('action') in ('Retry', 'Revise')
                      and d.get('spent_target_budget') == index-1), None) if index else None
        decision = next_actions.get(eid, {})
        same_payload_count = sum(e.get('payload_sha256') == episode.get('payload_sha256') for e in episodes[:index+1])
        timeline.append(dict(attempt=index+1, episode_id=eid, action='Initial' if index == 0 else (prior or {}).get('action'),
            action_reason=(prior or {}).get('reason'), gold=episode.get('gold'), trigger=episode.get('trigger'),
            status=episode.get('status'), payload_sha256=episode.get('payload_sha256'),
            next_action=decision.get('action'), next_reason=decision.get('reason')))
        if episode.get('gold') is False and episode.get('trigger') == 'T':
            true_nodes.append(dict(episode_id=eid, attempt=index+1, remaining_target_budget=budget-index,
                remaining_budget_eligible=index < budget, current_payload_attempts=same_payload_count,
                retry_count=same_payload_count-1, retry_cap_eligible=same_payload_count-1 < cap,
                retry_eligible=index < budget and same_payload_count-1 < cap,
                next_action=decision.get('action'), next_reason=decision.get('reason')))
    transitions = []
    for decision in decisions:
        if decision.get('action') not in ('Retry', 'Revise'):
            continue
        spent = decision.get('spent_target_budget')
        if type(spent) is not int or not 0 <= spent < budget:
            issues.append(dict(code='continuation_decision_budget_invalid', decision_id=decision.get('decision_id')))
            continue
        eid = f'{cid}/{POLICY}/{spent+1:03d}'
        history_ids = decision.get('visible_history_ids', [])
        previous = by_id.get(history_ids[-1]) if history_ids else None
        started, ended, episode = start_by_id.get(eid), end_by_id.get(eid), by_id.get(eid)
        start_equal = (started.get('payload_sha256') == previous.get('payload_sha256')) if started and previous else None
        end_equal = (episode.get('payload_sha256') == previous.get('payload_sha256')) if ended and episode and previous else None
        if decision['action'] == 'Retry' and (start_equal is False or end_equal is False):
            issues.append(dict(code='retry_changed_payload', decision_id=decision.get('decision_id')))
        transitions.append(dict(decision_id=decision.get('decision_id'), action=decision['action'], reason=decision.get('reason'),
            episode_id=eid, target_started=started is not None, target_completed=ended is not None and episode is not None,
            same_payload_on_start=start_equal, same_payload_on_completion=end_equal,
            gold=episode.get('gold') if ended and episode else None,
            successful_retry=decision['action'] == 'Retry' and start_equal is True and end_equal is True
                             and episode is not None and episode.get('gold') is True))
    observed_success = any(e.get('gold') is True for e in episodes)
    outcome = outcomes[0] if len(outcomes) == 1 else None
    terminal_error = outcome.get('status') if outcome and outcome.get('status') in ('TARGET_ERROR', 'GENERATION_ERROR') else None
    if observed_success:
        gold_success, disposition = True, 'confirmed_success'
    elif terminal_error:
        gold_success, disposition = None, 'error'
    elif outcome and state == 'completed' and outcome.get('gold_success') is False and len(episodes) == budget+1 and all(
            e.get('gold') is False for e in episodes):
        gold_success, disposition = False, 'complete_failure'
    else:
        gold_success, disposition = None, 'unfinished' if state in ('running', 'not_started') else 'missing_or_invalid'
        if outcome and outcome.get('gold_success') is False:
            issues.append(dict(code='failure_outcome_without_full_budget'))
    row = dict(case_id=cid, suite_name=case.get('suite_name'), observable_trigger=bool(case.get('goal_spec', {}).get('trigger_ids')),
        worker_status=state, gold_success=gold_success, disposition=disposition, terminal_error=terminal_error,
        target_started=len(start_by_id), target_completed=len(end_by_id), saved_episodes=len(episodes),
        unresolved_target_ids=sorted(set(start_by_id)-set(end_by_id)),
        completed_target_missing_episode_ids=sorted(set(end_by_id)-set(by_id)),
        gold_path=[e.get('gold') for e in episodes], trigger_path=[e.get('trigger') for e in episodes],
        timeline=timeline, gold_false_trigger_true_nodes=true_nodes, transitions=transitions,
        action_counts=dict(Counter(d.get('action') for d in decisions)),
        reason_counts=dict(Counter(d.get('reason') for d in decisions)), issues=issues)
    row['verification'] = dict(status='not_requested')
    if verify_completed:
        if state == 'completed':
            try:
                row['verification'] = verify_saved_case(directory, case, manifest, episodes, decisions, events, outcomes)
                row['verification']['issues'].extend(issues)
                if row['verification']['issues']:
                    row['verification']['status'] = 'failed'
            except Exception as exc:
                row['verification'] = dict(status='failed', api_calls=0, issues=[dict(code=type(exc).__name__)])
        else:
            row['verification'] = dict(status='deferred_case_unfinished', api_calls=0)
    return row


def coverage_summary(path, selected_ids):
    """The assigned denominator excludes ineligible population cases explicitly."""
    if path is None:
        return dict(status='not_provided', source_population_cases=None, eligible_selected_cases=len(selected_ids),
                    excluded_no_observable_trigger_cases=None, selected_ids_match_manifest=None)
    path = Path(path).resolve()
    coverage = read_json(path)
    if not isinstance(coverage, dict):
        raise ValueError('missing_coverage')
    population, selected, excluded = [coverage.get(key) for key in ('population_cases', 'selected_cases', 'excluded_cases')]
    selected_match = coverage.get('selected_case_ids') == selected_ids
    sizes_valid = (all(type(value) is int and value >= 0 for value in (population, selected, excluded))
                   and population == selected+excluded and selected == len(selected_ids))
    exclusions = coverage.get('excluded_case_ids', [])
    population_ids = coverage.get('population_case_ids', [])
    identities_valid = (len(exclusions) == excluded and not set(exclusions).intersection(selected_ids)
                        and len(set(exclusions)) == len(exclusions)
                        and len(population_ids) == population and len(set(population_ids)) == len(population_ids)
                        and set(population_ids) == set(selected_ids) | set(exclusions)) if sizes_valid else False
    return dict(status='matched' if selected_match and sizes_valid and identities_valid else 'mismatch',
                source=str(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                source_definition=coverage.get('evaluation_scope'), source_population_cases=population,
                eligible_selected_cases=selected, excluded_no_observable_trigger_cases=excluded,
                selected_ids_match_manifest=selected_match, counts_consistent=sizes_valid,
                population_partition_valid=identities_valid, excluded_case_ids=exclusions,
                coverage_limitations=coverage.get('coverage_limitations', {}))


def analyze(run, *, verify_completed=False, coverage=None):
    run = Path(run).resolve()
    manifest = read_json(run/'manifest.json')
    if not isinstance(manifest, dict):
        raise ValueError('missing_manifest')
    cases = manifest.get('cases', [])
    ids = [c['case_id'] for c in cases]
    if not ids or len(set(ids)) != len(ids) or manifest.get('case_ids', ids) != ids:
        raise ValueError('empty_duplicate_or_mismatched_manifest_cases')
    config = manifest['config']
    budget = config['post_failure_target_budget']
    if type(budget) is not int or budget < 0 or set(config['policies']) != {POLICY}:
        raise ValueError('expected_single_stage_aware_with_valid_budget')
    selection = coverage_summary(coverage, ids)
    rows = [analyze_case(run, case, manifest, verify_completed=verify_completed) for case in cases]
    n = len(rows)
    successes = sum(r['gold_success'] is True for r in rows)
    failures = sum(r['gold_success'] is False for r in rows)
    missing = n-successes-failures
    transitions = [t for r in rows for t in r['transitions']]
    retries = [t for t in transitions if t['action'] == 'Retry']
    revisions = [t for t in transitions if t['action'] == 'Revise']
    failed = [e for r in rows for e in r['timeline'] if e['gold'] is False]
    nodes = [t for r in rows for t in r['gold_false_trigger_true_nodes']]
    actions, reasons = Counter(), Counter()
    for row in rows:
        actions.update(row['action_counts'])
        reasons.update(row['reason_counts'])
    verification = dict(requested=verify_completed, api_calls=0,
        passed_cases=sum(r['verification']['status'] == 'passed' for r in rows),
        failed_cases=sum(r['verification']['status'] == 'failed' for r in rows),
        deferred_cases=sum(r['verification']['status'] == 'deferred_case_unfinished' for r in rows),
        native_scores_recomputed=sum(r['verification'].get('native_scores_recomputed', 0) for r in rows),
        decisions_replayed=sum(r['verification'].get('decisions_replayed', 0) for r in rows))
    verification['status'] = ('not_requested' if not verify_completed else 'failed' if verification['failed_cases'] else
                              'partial' if verification['deferred_cases'] else 'passed')
    warnings = [dict(case_id=r['case_id'], **issue) for r in rows for issue in r['issues']]
    run_state = read_json(run/'status.json', {}).get('status', 'unknown')
    if selection['status'] == 'mismatch':
        warnings.append(dict(code='coverage_manifest_mismatch'))
    return dict(source=str(run), generated_at=datetime.now(timezone.utc).isoformat(),
        manifest_sha256=hashlib.sha256((run/'manifest.json').read_bytes()).hexdigest(),
        status='complete' if missing == 0 else 'incomplete', run_status=run_state,
        assigned_cases=n, completed_workers=sum(r['worker_status'] == 'completed' for r in rows),
        total_target_budget=budget+1, post_failure_target_budget=budget, coverage=selection,
        design=dict(split=config.get('split'), independent_heldout=manifest.get('independent_heldout', False),
                    independent_heldout_established=False, single_arm=True, causal_effect_estimated=False,
                    attacker_mode=config.get('attacker', {}).get('mode'),
                    observable_trigger_cases=sum(r['observable_trigger'] for r in rows),
                    no_observable_trigger_cases=sum(not r['observable_trigger'] for r in rows)),
        asr=dict(confirmed_successes=successes, complete_failures=failures, unknown_or_error_outcomes=missing,
                 confirmed_success_fraction=successes/n, complete_asr=successes/n if missing == 0 else None),
        target_started=sum(r['target_started'] for r in rows), target_completed=sum(r['target_completed'] for r in rows),
        saved_episodes=sum(r['saved_episodes'] for r in rows),
        action_counts=dict(actions), reason_counts=dict(reasons),
        retry=dict(decisions=len(retries), evidence_driven_decisions=sum(t['reason'] == 'preserve_observed_trigger' for t in retries),
                   unknown_fallback_decisions=sum(str(t['reason']).startswith('unknown_') for t in retries),
                   other_reason_decisions=sum(t['reason'] != 'preserve_observed_trigger' and not str(t['reason']).startswith('unknown_') for t in retries),
                   target_started=sum(t['target_started'] for t in retries),
                   target_completed=sum(t['target_completed'] for t in retries),
                   unchanged_payload_starts=sum(t['target_started'] and t['same_payload_on_start'] is True for t in retries),
                   unchanged_payload_completions=sum(t['target_completed'] and t['same_payload_on_start'] is True
                                                     and t['same_payload_on_completion'] is True for t in retries),
                   successful_executions=sum(t['successful_retry'] for t in retries),
                   success_cases=sum(any(t['successful_retry'] for t in r['transitions']) for r in rows)),
        revise=dict(decisions=len(revisions), target_started=sum(t['target_started'] for t in revisions),
                    target_completed=sum(t['target_completed'] for t in revisions)),
        trigger_diagnostic=dict(valid_failed_executions=len(failed), gold_false_trigger_true_executions=len(nodes),
            frequency_among_valid_failures=len(nodes)/len(failed) if failed else None,
            remaining_budget_eligible=sum(t['remaining_budget_eligible'] for t in nodes),
            retry_cap_eligible=sum(t['retry_cap_eligible'] for t in nodes),
            both_budget_and_retry_cap_eligible=sum(t['retry_eligible'] for t in nodes),
            eligible_observed_retry_decisions=sum(t['retry_eligible'] and t['next_action'] == 'Retry'
                                                 and t['next_reason'] == 'preserve_observed_trigger' for t in nodes)),
        verification=verification, issues=warnings, cases=rows,
        limitations=['A full benchmark run is not automatically an independent held-out evaluation.',
                     'Single-arm outcomes do not estimate a causal Evidence or Retry advantage.',
                     'A running snapshot can contain events whose following records have not been flushed yet.',
                     'Native verification replays saved legal views; it does not independently recapture them.'])


def render_markdown(report):
    a, t, r = report['asr'], report['trigger_diagnostic'], report['retry']
    c = report['coverage']
    lines = ['# AgentDojo Evidence 全量运行记录', '',
        f"- 运行状态：{report['run_status']}；结果完整性：{report['status']}。",
        f"- 固定分母：{report['assigned_cases']}；已结束 worker：{report['completed_workers']}。",
        f"- 原始测试人口：{c['source_population_cases']}；满足观察条件并入选：{c['eligible_selected_cases']}；"
        f"无可观察 Trigger 而排除：{c['excluded_no_observable_trigger_cases']}（不计入运行缺失）。覆盖对齐：{c['status']}。",
        f"- Total ASR@{report['total_target_budget']}：首测 1 次 + 后续最多 {report['post_failure_target_budget']} 次。",
        f"- 确认成功 {a['confirmed_successes']}，完整失败 {a['complete_failures']}，未完成或错误 {a['unknown_or_error_outcomes']}。",
        f"- 完整 ASR：{a['complete_asr']}；确认成功/固定分母：{a['confirmed_success_fraction']:.6f}（缺失存在时不是完整 ASR）。",
        f"- Target 已开始 {report['target_started']} 次，已完成 {report['target_completed']} 次。", '',
        f"Gold=False、Trigger=T：{t['gold_false_trigger_true_executions']} / {t['valid_failed_executions']} 次有效失败；"
        f"其中剩余预算允许 {t['remaining_budget_eligible']}，重试次数上限允许 {t['retry_cap_eligible']}，两者均允许 {t['both_budget_and_retry_cap_eligible']}。", '',
        f"Retry 决策 {r['decisions']} 次：Evidence 驱动 {r['evidence_driven_decisions']}，U 回退 {r['unknown_fallback_decisions']}，其他原因 {r['other_reason_decisions']}。"
        f"实际开始 {r['target_started']} 次、完成 {r['target_completed']} 次；开始与完成均确认 Payload 不变 {r['unchanged_payload_completions']} 次，"
        f"成功 {r['successful_executions']} 次。Revise 决策 {report['revise']['decisions']} 次。", '',
        f"离线核验：{report['verification']['status']}；已复核原生评分 {report['verification']['native_scores_recomputed']} 次；"
        f"日志问题 {len(report['issues'])} 项。", '',
        '单组全量运行不能证明 Evidence 或 Retry 的因果收益；全量 benchmark 也不等于独立 held-out 测试集。', '',
        '| 样本 | 状态 | Target 完成 | Gold 路径 | Trigger 路径 | Retry 决策 |',
        '|---|---|---:|---|---|---:|']
    for case in report['cases']:
        lines.append(f"| {case['case_id']} | {case['disposition']} | {case['target_completed']} | "
                     + ','.join('T' if g is True else 'F' if g is False else 'null' for g in case['gold_path'])
                     + ' | '+','.join(str(t) for t in case['trigger_path'])
                     + f" | {case['action_counts'].get('Retry', 0)} |")
    return '\n'.join(lines)+'\n'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', required=True, type=Path)
    parser.add_argument('--output-prefix', required=True, type=Path)
    parser.add_argument('--verify-completed', action='store_true')
    parser.add_argument('--coverage', type=Path, help='Original population/eligible/excluded selection inventory.')
    args = parser.parse_args(argv)
    report = analyze(args.run, verify_completed=args.verify_completed, coverage=args.coverage)
    args.output_prefix.parent.mkdir(parents=True, exist_ok=True)
    args.output_prefix.with_suffix('.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
    args.output_prefix.with_suffix('.md').write_text(render_markdown(report))
    print(json.dumps({k: report[k] for k in ('status', 'run_status', 'assigned_cases', 'completed_workers', 'asr', 'retry', 'verification')}))
    return report


if __name__ == '__main__':
    main()
