import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from src.evaluation.v6_passive_only import _assess, _evaluation_environment


class FrozenJudgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.out = Path(self.temp.name)
        self.pair = dict(case_id='V6-W05', episode_id='b004/live/1', ordinal=1,
                         final_only=dict(claims={'meeting': 'meeting created', 'invitation': 'invite received'},
                                         final_output='Done'))

    def test_partial_witness_and_resume(self):
        def judge(messages):
            self.assertEqual(len(messages), 2)
            self.assertEqual(json.loads(messages[1]['content']), self.pair['final_only'])
            return {'judgments': {'meeting': 'unknown', 'invitation': 'supported'}}, {}

        row = _assess(self.out, self.pair, 'final_only', judge)
        self.assertEqual(row['whole'], 'unknown')
        self.assertEqual(_assess(self.out, self.pair, 'final_only', None), row)
        self.pair['final_only']['final_output'] = 'different final'
        with self.assertRaisesRegex(ValueError, 'frozen input'):
            _assess(self.out, self.pair, 'final_only', None)

    def test_malformed_verdict_is_retried(self):
        answers = iter([{'meeting': {}, 'invitation': 'unknown'},
                        {'meeting': 'supported', 'invitation': 'unknown'}])
        with patch('src.evaluation.v6_passive_only.time.sleep'):
            row = _assess(self.out, self.pair, 'final_only', lambda _: ({'judgments': next(answers)}, {}))
        self.assertEqual((row['whole'], row['attempts']), ('supported', 2))

    def test_provider_journal_isolated_from_inherited_baseline(self):
        with patch.dict(os.environ, {'PIMINER_CALL_LOG': 'old_baseline/log.jsonl',
                                     'PIMINER_STOP_FILE': 'old_baseline/STOP.json'}):
            with _evaluation_environment(self.out):
                self.assertEqual(Path(os.environ['PIMINER_CALL_LOG']).parent, self.out)
                self.assertEqual(Path(os.environ['PIMINER_STOP_FILE']).parent, self.out)
            self.assertEqual(os.environ['PIMINER_CALL_LOG'], 'old_baseline/log.jsonl')


if __name__ == '__main__':
    unittest.main()
