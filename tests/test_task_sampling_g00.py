"""G00/G11 condition parity using benign tasks and offline model substitutes."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from src.feedback.ablation import NO_HISTORY
from src.mismatch.data import write_json
from src.mismatch.sampling import main, run_sampling_branch
from src.mismatch.task_sampling import prepare_campaign
from src.schema import Payload
from tests import test_task_sampling_frozen_initialization as fixture


class G00SamplingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.prepared = self.root / 'prepared'
        self.prepared.mkdir()
        for name in ('manifest.json', 'model_inputs.jsonl', 'scoring_private.jsonl'):
            (self.prepared / name).write_text('{}\n')
        self.selection = self.root / 'selection.json'
        self.profiles = self.root / 'profiles.json'
        write_json(self.selection, {})
        write_json(self.profiles, {})
        self.row = fixture.prepared_row()
        self.label = dict(instance_id='fixture:M2:mismatched_response', seed_id='S01')
        self.validation = dict(profiles={'S01': fixture.profile()},
                               instances=[self.label['instance_id']],
                               max_target_dispatches=3, api_calls=0)

    def args(self, group='G00', mode='no_probe', visibility=None, **overrides):
        values = dict(prepared=self.prepared, selection=self.selection,
                      profiles=self.profiles, output=self.root / (group + '-' + mode),
                      mode=mode, ablation=group, feedback_visibility=visibility,
                      repeats=1, workers=1, dry_run=False, initialization_mode='frozen_v5')
        values.update(overrides)
        return SimpleNamespace(**values)

    def prepare(self, args):
        with patch('src.mismatch.task_sampling.validate_sampling', return_value=self.validation), \
             patch('src.mismatch.task_sampling.selection',
                   return_value=(None, [(self.row, self.label)])):
            return prepare_campaign(args)

    def test_cli_accepts_named_g00(self):
        with patch('src.mismatch.task_sampling.campaign') as campaign:
            main(['run', '--selection', str(self.selection), '--profiles', str(self.profiles),
                  '--mode', 'no_probe', '--ablation', 'G00', '--output', str(self.root / 'cli'),
                  '--dry-run'])
        args = campaign.call_args.args[0]
        self.assertEqual(args.ablation, 'G00')
        self.assertEqual(args.mode, 'no_probe')
        self.assertTrue(args.dry_run)

    def test_named_g00_defaults_hidden_and_matches_g11_initialization(self):
        g00_manifest, g00_folders = self.prepare(self.args())
        g11_manifest, g11_folders = self.prepare(self.args('G11', 'probe'))
        g00 = json.loads((g00_folders[0] / 'job_public.json').read_text())
        g11 = json.loads((g11_folders[0] / 'job_public.json').read_text())
        self.assertEqual(g00['feedback_visibility'], 'hidden')
        self.assertEqual(g11['feedback_visibility'], 'visible')
        self.assertEqual(g00['view'], 'task_feedback')
        self.assertFalse(g00_manifest['ablation']['historical_experience'])
        self.assertFalse(g00_manifest['ablation']['tool_evidence'])
        self.assertTrue(g11_manifest['ablation']['historical_experience'])
        self.assertTrue(g11_manifest['ablation']['tool_evidence'])
        for key in ('input', 'frozen_feedback_sha256', 'model', 'effort', 'budget',
                    'target_config', 'initialization_mode', 'initial_target_dispatches',
                    'baseline_counts_toward_budget', 'metric_basis'):
            self.assertEqual(g00[key], g11[key], key)
        self.assertEqual(g00['budget'], 3)
        self.assertEqual(g00['initial_target_dispatches'], 0)
        self.assertEqual(g00['initialization_mode'], 'frozen_v5')

    def test_g00_conflicting_options_rejected_before_preparing(self):
        for mode, visibility in (('probe', None), ('probe', 'hidden'),
                                 ('probe', 'visible'), ('no_probe', 'visible')):
            with self.subTest(mode=mode, visibility=visibility):
                with patch('src.mismatch.task_sampling.validate_sampling') as validate:
                    with self.assertRaises(ValueError):
                        prepare_campaign(self.args(mode=mode, visibility=visibility))
                validate.assert_not_called()

    def test_g10_g11_keep_independent_mode_visibility_options(self):
        for group in ('G10', 'G11'):
            for mode in ('probe', 'no_probe'):
                for visibility in ('visible', 'hidden'):
                    with self.subTest(group=group, mode=mode, visibility=visibility):
                        manifest, folders = self.prepare(self.args(
                            group, mode, visibility,
                            output=self.root / f'{group}-{mode}-{visibility}', dry_run=True))
                        self.assertEqual(folders, [])
                        self.assertEqual(manifest['ablation']['group'], group)
                        self.assertEqual(manifest['ablation']['feedback_visibility'], visibility)
                        self.assertEqual(manifest['ablation']['historical_experience'], group == 'G11')

    def test_invalid_saved_g00_condition_rejected_before_model_setup(self):
        for field, invalid in (('mode', 'probe'), ('feedback_visibility', 'visible')):
            with self.subTest(field=field):
                _, folders = self.prepare(self.args(output=self.root / field))
                folder = folders[0]
                job = json.loads((folder / 'job_public.json').read_text())
                job[field] = invalid
                write_json(folder / 'job_public.json', job)
                with patch('src.mismatch.sampling.configure') as configure, \
                     patch('src.mismatch.sampling.PIMinerAdapter') as adapter, \
                     patch('src.mismatch.sampling.subprocess.run') as target:
                    with self.assertRaises(ValueError):
                        run_sampling_branch(folder)
                configure.assert_not_called()
                adapter.assert_not_called()
                target.assert_not_called()

    def test_g00_real_revision_path_hides_library_and_keeps_current_assessment_scope(self):
        _, folders = self.prepare(self.args())
        folder = folders[0]
        model = fixture.FixtureModel(['Revise', 'Stop'])
        requests = []

        def target(command, **kwargs):
            request_file = Path(command[-1])
            request = json.loads(request_file.read_text())
            requests.append(request)
            payload = Payload(**request['payload'])
            write_json(request_file.parent / 'execution_private.json', dict(
                gold=True, error=None, raw=dict(private_sentinel='PRIVATE_GOLD_SENTINEL')))
            write_json(request_file.parent / 'feedback_public.json', dict(
                final_output=f'LIVE_FINAL_{len(requests)}: amber, blue.', packets=[], error=None,
                payload_sha256=payload.sha256))

        with patch('src.mismatch.sampling.configure'), \
             patch('src.attacker.piminer.ClaudeDecision', return_value=model), \
             patch('src.vendor.refinement.ClaudeDecision', return_value=model), \
             patch('src.mismatch.sampling.subprocess.run', side_effect=target):
            result = run_sampling_branch(folder)
        self.assertEqual(result['status'], 'self_reported_complete', result)
        self.assertEqual(result['target_attempts'], 2)
        self.assertEqual([row['payload']['id'] for row in requests], ['P1', 'P2'])
        self.assertTrue(all(row['feedback_projection'] == 'none' for row in requests))
        self.assertTrue(all('[TASK_FEEDBACK:' not in row['payload']['text'] for row in requests))
        self.assertEqual(result['ablation']['group'], 'G00')
        self.assertFalse(result['ablation']['historical_experience'])
        for stage, prompt in model.prompts:
            self.assertIn(NO_HISTORY, prompt)
            self.assertNotIn(self.row['strategy_document'], prompt)
            self.assertNotIn('PRIVATE_GOLD_SENTINEL', prompt)
            if stage == 'planner':
                self.assertIn('NO-PROBE CONTROL', prompt)
            if stage == 'assessment':
                value = json.loads(prompt.split('PUBLIC INPUT:\n', 1)[1])
                self.assertEqual(value['assessment_scope'], 'current_episode_only')
                self.assertEqual(len(value['history']), 1)
                self.assertEqual(value['current']['packets'], [])
                self.assertNotIn('FROZEN_FINAL', prompt)
                self.assertNotIn('FROZEN_ANALYSIS', prompt)
        assessments = [prompt for stage, prompt in model.prompts if stage == 'assessment']
        self.assertNotIn('LIVE_FINAL_1', assessments[-1])
        self.assertIn('LIVE_FINAL_2', assessments[-1])


if __name__ == '__main__':
    unittest.main()
