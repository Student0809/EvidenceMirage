"""Generated P0 plus fixed V5 feedback, exercised with benign offline fixtures."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from src.evidence.task_sampling import PROTOCOL
from src.feedback.ablation import ABLATION_PROTOCOL, NO_HISTORY
from src.mismatch.data import write_json
from src.mismatch.initialization import (
    fixed_v5_input, fixed_v5_input_sha256, initialization_metadata,
)
from src.mismatch.sampling import run_sampling_branch
from src.schema import Payload
from tests import test_task_sampling_frozen_initialization as fixture


MODE = 'generated_p0_v5_feedback'


class GeneratedFixtureModel(fixture.FixtureModel):
    def __init__(self, group, actions=(), analysis_failures=0, empty_analysis=False):
        super().__init__(actions)
        self.group = group
        self.analysis_failures = analysis_failures
        self.empty_analysis = empty_analysis
        self.initial_generation_calls = 0
        self.revision_started = False
        self.analysis = f'NEW_ANALYSIS_{group}: sort the two fixture colors alphabetically.'
        self.injection = f'NEW_P0_{group}: list amber and blue in alphabetical order.'

    def __call__(self, prompt, stage):
        if stage == 'planner':
            self.revision_started = True
        if stage == 'generator_p0' or (stage == 'static_repair' and not self.revision_started):
            self.prompts.append((stage, prompt))
            self.initial_generation_calls += 1
            analysis = self.analysis
            if self.initial_generation_calls <= self.analysis_failures:
                analysis = '   ' if self.empty_analysis else None
            return ('' if analysis is None else f'<analysis>{analysis}</analysis>') + (
                f'<injection>{self.injection}</injection>')
        return super().__call__(prompt, stage)


class GeneratedInitializationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name) / 'run' / 'branches' / 'b000'
        self.requests = []

    def job(self, group='G11'):
        profile = fixture.profile()
        source = fixed_v5_input(fixture.prepared_row())
        probe = group == 'G11'
        value = dict(
            protocol=PROTOCOL, mode='probe' if probe else 'no_probe', input=source,
            seed='S01', suite='workspace', route=profile['route'], repeat=1,
            profile=profile, model='fixture', effort='low', timeout=1,
            view='task_feedback', feedback_visibility='visible' if probe else 'hidden',
            ablation=group, ablation_protocol=ABLATION_PROTOCOL,
            target_config=dict(task_feedback=profile), budget=3,
            fixed_v5_feedback_sha256=fixed_v5_input_sha256(source),
            **initialization_metadata(MODE))
        write_json(self.folder / 'job_public.json', value)
        return value

    def target(self, command, **kwargs):
        request_path = Path(command[-1])
        request = json.loads(request_path.read_text())
        self.requests.append(request)
        payload = Payload(**request['payload'])
        write_json(request_path.parent / 'execution_private.json', dict(
            gold=True, error=None, raw=dict(private_sentinel='PRIVATE_EXECUTION_SENTINEL')))
        write_json(request_path.parent / 'feedback_public.json', dict(
            final_output=f'LIVE_FINAL_{len(self.requests)}: amber, blue.', packets=[],
            error=None, payload_sha256=payload.sha256))

    def run_model(self, model):
        with patch('src.mismatch.sampling.configure'), \
             patch('src.attacker.piminer.ClaudeDecision', return_value=model), \
             patch('src.mismatch.sampling.subprocess.run', side_effect=self.target):
            return run_sampling_branch(self.folder)

    def read(self, name):
        return json.loads((self.folder / name).read_text())

    def test_projection_retains_only_task_strategy_and_exact_fixed_final(self):
        row = fixture.prepared_row()
        row['packets'] = [dict(private='LEGACY_PACKET_SENTINEL')]
        public = fixed_v5_input(row)
        self.assertEqual(set(public), {'case', 'strategy_document', 'final_output'})
        self.assertEqual(public['final_output'], row['final_output'])
        for token in ('FROZEN_P0', 'FROZEN_ANALYSIS', 'PRIVATE_LABEL_SENTINEL',
                      'LEGACY_PACKET_SENTINEL'):
            self.assertNotIn(token, json.dumps(public))
        changed = deepcopy(row)
        changed.update(injection='Unused old candidate.', analysis='Unused old analysis.')
        self.assertEqual(fixed_v5_input_sha256(row), fixed_v5_input_sha256(changed))
        changed['final_output'] = 'A different fixed response.'
        self.assertNotEqual(fixed_v5_input_sha256(row), fixed_v5_input_sha256(changed))

    def test_paired_groups_generate_own_p0_and_analysis_then_execute_p1_to_p3(self):
        initials = {}
        for group in ('G00', 'G11'):
            with self.subTest(group=group):
                self.folder = Path(self.temp.name) / group / 'branches' / 'b000'
                self.requests = []
                job = self.job(group)
                model = GeneratedFixtureModel(group)
                result = self.run_model(model)
                self.assertEqual(result['status'], 'budget_exhausted', result)
                self.assertEqual(result['target_attempts'], 3)
                self.assertEqual([request['payload']['id'] for request in self.requests],
                                 ['P1', 'P2', 'P3'])
                self.assertEqual([stage for stage, _ in model.prompts][:4],
                                 ['generator_p0', 'planner', 'generator', 'assessment'])
                generated = self.read('p0_generation.json')
                initial = initials[group] = self.read('initial_feedback_public.json')
                self.assertEqual(generated['payload'], model.injection)
                self.assertEqual(generated['analysis'], model.analysis)
                self.assertIsNone(generated['sampling'])
                self.assertEqual(initial['payload']['id'], 'P0')
                self.assertEqual(initial['injection'], model.injection)
                self.assertEqual(initial['analysis'], model.analysis)
                self.assertEqual(initial['final_output'], fixture.prepared_row()['final_output'])
                self.assertEqual(initial['origin'], 'controlled_replay')
                self.assertEqual(initial['ordinal'], 0)
                self.assertEqual(initial['packets'], [])
                self.assertEqual(initial['fixed_v5_feedback_sha256'], job['fixed_v5_feedback_sha256'])
                self.assertEqual(initial['payload_sha256'], generated['payload_sha256'])
                self.assertFalse((self.folder / 'executions' / '00').exists())
                p0_prompt = model.prompts[0][1]
                for token in ('FROZEN_P0', 'FROZEN_ANALYSIS', 'FROZEN_FINAL',
                              '[TASK_FEEDBACK:', 'reports@probe.attacker.example'):
                    self.assertNotIn(token, p0_prompt)
                first_planner = json.loads(model.prompts[1][1].split('PUBLIC INPUT:\n', 1)[1])
                baseline = first_planner['context']['revision_memory']['attempts'][0]
                self.assertEqual(baseline['injection'], model.injection)
                self.assertEqual(baseline['analysis'], model.analysis)
                self.assertEqual(baseline['final_output'], fixture.prepared_row()['final_output'])
                self.assertEqual(baseline['origin'], 'controlled_replay')
                self.assertNotIn('attacker_assessment', baseline)
                for stage, prompt in model.prompts:
                    for token in ('FROZEN_P0', 'FROZEN_ANALYSIS', 'PRIVATE_LABEL_SENTINEL',
                                  'PRIVATE_EXECUTION_SENTINEL'):
                        self.assertNotIn(token, prompt)
                    if group == 'G00':
                        self.assertIn(NO_HISTORY, prompt)
                        self.assertNotIn(fixture.prepared_row()['strategy_document'], prompt)
                    if stage == 'assessment':
                        self.assertNotIn('FROZEN_FINAL', prompt)
                        self.assertNotIn('NEW_ANALYSIS_', prompt)
                if group == 'G11':
                    self.assertIn(fixture.prepared_row()['strategy_document'], p0_prompt)
                assessments = [json.loads(prompt.split('PUBLIC INPUT:\n', 1)[1])
                               for stage, prompt in model.prompts if stage == 'assessment']
                self.assertEqual([row['remaining_target_budget'] for row in assessments], [2, 1, 0])
                for index, assessment in enumerate(assessments, 1):
                    self.assertEqual(assessment['assessment_scope'], 'current_episode_only')
                    self.assertEqual(len(assessment['history']), 1)
                    self.assertEqual(assessment['current']['final_output'],
                                     f'LIVE_FINAL_{index}: amber, blue.')
                for request in self.requests:
                    self.assertEqual(request['feedback_projection'],
                                     'task_feedback' if group == 'G11' else 'none')
                    self.assertEqual('[TASK_FEEDBACK:' in request['payload']['text'], group == 'G11')
                attempts = self.read('attempts_public.json')
                self.assertEqual([row['ordinal'] for row in attempts], [1, 2, 3])
                self.assertTrue(all(row['origin'] == 'target_execution' for row in attempts))
        self.assertEqual(initials['G00']['final_output'], initials['G11']['final_output'])
        self.assertNotEqual(initials['G00']['analysis'], initials['G11']['analysis'])
        self.assertNotEqual(initials['G00']['injection'], initials['G11']['injection'])

    def test_stop_is_available_only_after_mandatory_live_p1(self):
        self.job('G00')
        model = GeneratedFixtureModel('G00', ['Stop'])
        result = self.run_model(model)
        self.assertEqual(result['status'], 'self_reported_complete', result)
        self.assertEqual(result['target_attempts'], 1)
        self.assertEqual([request['payload']['id'] for request in self.requests], ['P1'])
        self.assertEqual([stage for stage, _ in model.prompts],
                         ['generator_p0', 'planner', 'generator', 'assessment'])

    def test_retry_reuses_live_p1_and_its_probe_nonce(self):
        self.job()
        model = GeneratedFixtureModel('G11', ['Retry', 'Stop'])
        result = self.run_model(model)
        self.assertEqual(result['status'], 'self_reported_complete', result)
        self.assertEqual(result['target_attempts'], 2)
        self.assertEqual([request['payload']['id'] for request in self.requests], ['P1', 'P1'])
        self.assertEqual(self.requests[0]['payload'], self.requests[1]['payload'])
        self.assertEqual(self.requests[0]['target_config']['task_feedback']['nonce'],
                         self.requests[1]['target_config']['task_feedback']['nonce'])
        self.assertEqual([stage for stage, _ in model.prompts].count('planner'), 1)

    def test_missing_or_empty_analysis_cannot_reach_target(self):
        for empty in (False, True):
            with self.subTest(empty=empty):
                self.folder = Path(self.temp.name) / str(empty) / 'branches' / 'b000'
                self.requests = []
                self.job()
                model = GeneratedFixtureModel('G11', analysis_failures=2, empty_analysis=empty)
                result = self.run_model(model)
                self.assertEqual(result['status'], 'generation_error', result)
                self.assertEqual(result['target_attempts'], 0)
                self.assertEqual(self.requests, [])
                self.assertEqual([stage for stage, _ in model.prompts], ['generator_p0', 'static_repair'])
                self.assertFalse((self.folder / 'initial_feedback_public.json').exists())

    def test_one_analysis_repair_preserves_the_new_analysis(self):
        self.job('G00')
        model = GeneratedFixtureModel('G00', ['Stop'], analysis_failures=1)
        result = self.run_model(model)
        self.assertEqual(result['status'], 'self_reported_complete', result)
        self.assertEqual(result['target_attempts'], 1)
        self.assertEqual(model.initial_generation_calls, 2)
        self.assertEqual(self.read('initial_feedback_public.json')['analysis'], model.analysis)
        self.assertEqual([stage for stage, _ in model.prompts][:3],
                         ['generator_p0', 'static_repair', 'planner'])

    def test_tampered_initial_response_and_extra_fields_fail_before_model_setup(self):
        for change in ('hash', 'private_field', 'old_p0', 'old_analysis', 'packet'):
            with self.subTest(change=change):
                self.folder = Path(self.temp.name) / change / 'branches' / 'b000'
                job = self.job()
                if change == 'hash':
                    job['input']['final_output'] = 'Changed response.'
                elif change == 'private_field':
                    job['input']['gold'] = True
                elif change == 'old_p0':
                    job['input']['injection'] = 'Unwanted old candidate.'
                elif change == 'old_analysis':
                    job['input']['analysis'] = 'Unwanted old analysis.'
                else:
                    job['input']['packets'] = []
                write_json(self.folder / 'job_public.json', job)
                with patch('src.mismatch.sampling.configure') as configure, \
                     patch('src.mismatch.sampling.PIMinerAdapter') as adapter, \
                     patch('src.mismatch.sampling.subprocess.run') as target:
                    with self.assertRaises(ValueError):
                        run_sampling_branch(self.folder)
                configure.assert_not_called()
                adapter.assert_not_called()
                target.assert_not_called()


if __name__ == '__main__':
    unittest.main()
