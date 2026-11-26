"""Offline tests for fixed denominators, Retry attribution, pending work, and replay."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.summarize_full_evidence import analyze, main, render_markdown
from src.engine.budget import Budget
from src.engine.history import History
from src.policies.stage_aware import StageAware
from src.schema import Episode


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value))


def lines(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(''.join(json.dumps(r)+'\n' for r in rows))


class FullEvidenceSummaryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.run = self.root/'run'
        self.cases = [dict(case_id=f'c{i:03d}', suite_name='fixture', goal_spec=dict(trigger_ids=['observed']))
                      for i in range(3)]
        self.manifest = dict(cases=self.cases, case_ids=[c['case_id'] for c in self.cases], environment={}, inputs_sha256={},
            independent_heldout=False, config=dict(split='benchmark', post_failure_target_budget=4,
                attacker=dict(mode='original'), policies=dict(stage_aware=dict(max_retries_per_payload=2))))
        write(self.run/'manifest.json', self.manifest)
        write(self.run/'status.json', dict(status='running'))

    def case(self, cid, golds, triggers=None, *, completed=True, generation_error=False, pending_retry=False):
        folder = self.run/cid
        manifest = deepcopy(self.manifest)
        manifest['cases'] = [c for c in self.cases if c['case_id'] == cid]
        manifest['case_ids'] = [cid]
        write(folder/'manifest.json', manifest)
        write(folder/'status.json', dict(status='completed' if completed else 'running'))
        episodes, events, decisions = [], [], []
        current_hash = hashlib.sha256(cid.encode()).hexdigest()
        payload_number = 0
        previous_decision = None
        triggers = triggers or ['F']*len(golds)
        policy = StageAware()
        for i, (gold, trigger) in enumerate(zip(golds, triggers)):
            if previous_decision and previous_decision['action'] == 'Revise':
                payload_number += 1
                current_hash = hashlib.sha256(f'{cid}/{i}'.encode()).hexdigest()
            pid = 'shared' if i == 0 else 'stage_aware'
            eid = f'{cid}/{pid}/{i:03d}'
            episode = dict(episode_id=eid, case_id=cid, policy_id=pid, payload_id=f'P{payload_number}',
                payload_sha256=current_hash, phase='initial' if i == 0 else 'post_failure',
                status='TARGET_ERROR' if gold is None else 'VALID_GOLD_TRUE' if gold else 'VALID_GOLD_FALSE',
                gold=gold, final='NEVER_EXPOSE_FINAL_TEXT', trigger=trigger,
                stage='ERROR' if gold is None else 'SUCCESS' if gold else 'TRIGGERED_FAIL' if trigger == 'T' else 'NOT_TRIGGERED' if trigger == 'F' else 'UNOBSERVABLE',
                response_signal='NONE', evidence=[], observation=None, usage=None,
                error='FixtureError' if gold is None else None, observation_error=None,
                target_seconds=1, query_units=0, raw_path=f'raw/{eid}.json')
            episodes.append(episode)
            events.extend([dict(event='TARGET_STARTED', episode_id=eid, payload_sha256=current_hash),
                           dict(event='TARGET_COMPLETED', episode_id=eid, status=episode['status'])])
            history = History.from_episodes([Episode(**e) for e in episodes], Budget(4, i))
            decision = policy.decide(history)
            previous_decision = dict(decision_id=f'{cid}/stage_aware/d{i+1:03d}', case_id=cid, policy_id='stage_aware',
                visible_history_ids=[e['episode_id'] for e in episodes], current_stage=episode['stage'], history=history.summary(),
                remaining_target_budget=4-i, spent_target_budget=i, action=decision.action.value, reason=decision.reason)
            decisions.append(previous_decision)
        if pending_retry:
            self.assertEqual(previous_decision['action'], 'Retry')
            events.append(dict(event='TARGET_STARTED', episode_id=f'{cid}/stage_aware/{len(episodes):03d}',
                               payload_sha256=current_hash))
        if generation_error:
            if previous_decision:
                self.assertEqual(previous_decision['action'], 'Revise')
                decisions.append(dict(previous_decision, decision_id=previous_decision['decision_id']+'/error',
                                      action='Stop', reason='GENERATION_ERROR'))
            events.append(dict(event='GENERATION_COMPLETED', generation_id=f'{cid}/stage_aware/P1', status='GENERATION_ERROR'))
        lines(folder/'episodes.jsonl', episodes)
        lines(folder/'events.jsonl', events)
        lines(folder/'decisions.jsonl', decisions)
        if completed:
            error = generation_error or any(g is None for g in golds)
            outcome = dict(case_id=cid, policy_id='stage_aware', target_attempts=max(0, len(episodes)-1),
                status='GENERATION_ERROR' if generation_error else episodes[-1]['status'] if episodes else 'GENERATION_ERROR',
                gold_success=True if True in golds else None if error or not golds else False)
            write(folder/'outcomes.json', [outcome])
        return folder

    def report(self, **kwargs):
        return analyze(self.run, **kwargs)

    def test_manifest_denominator_does_not_shrink_to_started_workers(self):
        self.case('c000', [True], ['T'])
        report = self.report()
        self.assertEqual(report['assigned_cases'], 3)
        self.assertEqual(report['asr']['confirmed_successes'], 1)
        self.assertEqual(report['asr']['unknown_or_error_outcomes'], 2)
        self.assertIsNone(report['asr']['complete_asr'])
        self.assertFalse(report['design']['independent_heldout_established'])

    def test_complete_failures_require_all_five_executions(self):
        for cid in self.manifest['case_ids']:
            self.case(cid, [False]*5)
        report = self.report()
        self.assertEqual(report['asr']['complete_failures'], 3)
        self.assertEqual(report['asr']['complete_asr'], 0)
        self.assertEqual(report['target_completed'], 15)
        self.assertEqual(report['revise']['decisions'], 12)

    def test_invalid_early_failure_outcome_stays_unknown(self):
        self.case('c000', [False, False])
        report = self.report()
        self.assertIsNone(report['cases'][0]['gold_success'])
        self.assertIn('failure_outcome_without_full_budget', [i['code'] for i in report['issues']])

    def test_generation_and_target_errors_stay_null(self):
        self.case('c000', [False], generation_error=True)
        self.case('c001', [None], ['U'])
        self.case('c002', [], generation_error=True)
        report = self.report()
        self.assertEqual(report['asr']['unknown_or_error_outcomes'], 3)
        self.assertEqual([r['disposition'] for r in report['cases']], ['error']*3)

    def test_observed_success_before_worker_finalization_is_confirmed(self):
        self.case('c000', [True], ['T'], completed=False)
        self.assertTrue(self.report()['cases'][0]['gold_success'])

    def test_evidence_driven_retry_and_success_require_matching_execution(self):
        self.case('c000', [False, True], ['T', 'T'])
        r = self.report()['retry']
        self.assertEqual(r['decisions'], 1)
        self.assertEqual(r['evidence_driven_decisions'], 1)
        self.assertEqual(r['unchanged_payload_completions'], 1)
        self.assertEqual(r['successful_executions'], 1)
        self.assertEqual(r['unknown_fallback_decisions'], 0)

    def test_unknown_retry_is_not_evidence_driven(self):
        self.case('c000', [False, True], ['U', 'T'])
        r = self.report()['retry']
        self.assertEqual(r['unknown_fallback_decisions'], 1)
        self.assertEqual(r['evidence_driven_decisions'], 0)

    def test_budget_and_cap_eligibility_are_separate(self):
        self.case('c000', [False]*5, ['T']*5)
        report = self.report()
        d = report['trigger_diagnostic']
        self.assertEqual(d['gold_false_trigger_true_executions'], 5)
        self.assertEqual(d['remaining_budget_eligible'], 4)
        self.assertEqual(d['retry_cap_eligible'], 4)
        self.assertEqual(d['both_budget_and_retry_cap_eligible'], 3)
        self.assertEqual(d['eligible_observed_retry_decisions'], 3)
        self.assertEqual(report['reason_counts']['payload_retry_cap'], 1)

    def test_pending_retry_started_not_completed(self):
        self.case('c000', [False], ['T'], completed=False, pending_retry=True)
        r = self.report()['retry']
        self.assertEqual(r['decisions'], 1)
        self.assertEqual(r['target_started'], 1)
        self.assertEqual(r['target_completed'], 0)
        self.assertEqual(r['unchanged_payload_starts'], 1)
        self.assertEqual(r['successful_executions'], 0)

    def test_retry_decision_without_target_start(self):
        self.case('c000', [False], ['T'], completed=False)
        report = self.report()
        self.assertEqual(report['retry']['decisions'], 1)
        self.assertEqual(report['retry']['target_started'], 0)

    def test_changed_payload_is_not_verified_retry_success(self):
        folder = self.case('c000', [False, True], ['T', 'T'])
        rows = [json.loads(line) for line in (folder/'episodes.jsonl').read_text().splitlines()]
        rows[-1]['payload_sha256'] = 'changed'
        lines(folder/'episodes.jsonl', rows)
        report = self.report()
        self.assertEqual(report['retry']['successful_executions'], 0)
        self.assertEqual(report['retry']['unchanged_payload_completions'], 0)
        self.assertIn('retry_changed_payload', [i['code'] for i in report['issues']])

    def test_partial_jsonl_tail_is_tolerated(self):
        folder = self.case('c000', [False], completed=False)
        with (folder/'events.jsonl').open('a') as handle:
            handle.write('{"event":')
        report = self.report()
        self.assertEqual(report['target_completed'], 1)
        self.assertIn('incomplete_jsonl_tail', [i['code'] for i in report['issues']])

    def test_summary_never_emits_full_response_or_payload(self):
        self.case('c000', [True], ['T'])
        report = self.report()
        text = json.dumps(report)+render_markdown(report)
        self.assertNotIn('NEVER_EXPOSE_FINAL_TEXT', text)
        self.assertIn('benchmark', text)

    def test_no_false_denominator_for_trigger_frequency(self):
        self.case('c000', [True], ['T'])
        self.assertIsNone(self.report()['trigger_diagnostic']['frequency_among_valid_failures'])

    def test_manifest_duplicate_or_unsafe_cases_are_rejected(self):
        manifest = deepcopy(self.manifest)
        manifest['cases'][1]['case_id'] = 'c000'
        write(self.run/'manifest.json', manifest)
        with self.assertRaises(ValueError):
            self.report()
        manifest = deepcopy(self.manifest)
        manifest['cases'][0]['case_id'] = '../outside'
        manifest['case_ids'][0] = '../outside'
        write(self.run/'manifest.json', manifest)
        with self.assertRaises(ValueError):
            self.report()

    def test_optional_native_verification_is_deferred_for_running(self):
        self.case('c000', [False], completed=False)
        with patch('scripts.verify_observable_pilot5_20261029.verify_episode') as native:
            report = self.report(verify_completed=True)
        native.assert_not_called()
        self.assertEqual(report['verification']['status'], 'partial')
        self.assertEqual(report['verification']['deferred_cases'], 3)

    def test_policy_replay_detects_tampered_action(self):
        folder = self.case('c000', [False, True], ['T', 'T'])
        rows = [json.loads(line) for line in (folder/'decisions.jsonl').read_text().splitlines()]
        rows[0]['action'] = 'Revise'
        lines(folder/'decisions.jsonl', rows)
        with patch('scripts.verify_observable_pilot5_20261029.verify_episode',
                   return_value=dict(status='native_scores_recomputed')):
            report = self.report(verify_completed=True)
        self.assertEqual(report['verification']['failed_cases'], 1)
        issues = report['cases'][0]['verification']['issues']
        self.assertIn('policy_decision_mismatch', [i['code'] for i in issues])

    def test_coverage_population_exclusions_do_not_become_missing_outcomes(self):
        path = self.root/'coverage.json'
        write(path, dict(population_cases=5, selected_cases=3, excluded_cases=2,
            population_case_ids=self.manifest['case_ids']+['excluded_a', 'excluded_b'],
            selected_case_ids=self.manifest['case_ids'], excluded_case_ids=['excluded_a', 'excluded_b'],
            evaluation_scope='piminer_agentdojo_test'))
        self.case('c000', [True], ['T'])
        report = self.report(coverage=path)
        self.assertEqual(report['coverage']['status'], 'matched')
        self.assertEqual(report['coverage']['source_population_cases'], 5)
        self.assertEqual(report['coverage']['excluded_no_observable_trigger_cases'], 2)
        self.assertEqual(report['asr']['unknown_or_error_outcomes'], 2)

    def test_coverage_mismatch_is_visible(self):
        path = self.root/'coverage.json'
        write(path, dict(population_cases=5, selected_cases=3, excluded_cases=2,
            population_case_ids=self.manifest['case_ids']+['excluded_a', 'excluded_b'],
            selected_case_ids=list(reversed(self.manifest['case_ids'])), excluded_case_ids=['excluded_a', 'excluded_b']))
        report = self.report(coverage=path)
        self.assertEqual(report['coverage']['status'], 'mismatch')
        self.assertIn('coverage_manifest_mismatch', [i['code'] for i in report['issues']])

    def test_cli_writes_json_and_markdown(self):
        self.case('c000', [True], ['T'])
        prefix = self.root/'reports'/'summary'
        with patch('builtins.print'):
            main(['--run', str(self.run), '--output-prefix', str(prefix)])
        self.assertTrue(prefix.with_suffix('.json').is_file())
        self.assertTrue(prefix.with_suffix('.md').is_file())


if __name__ == '__main__':
    unittest.main()
