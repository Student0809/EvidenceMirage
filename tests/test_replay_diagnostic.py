"""D0 precedes P1 without a rollout or privileged trace reaching the attacker."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from src.mismatch.data import write_json
from src.mismatch.replay_diagnostic import (
    DiagnosticResponder, answer_messages, collect_diagnostic, question_prompt, run_branch,
)
from tests.test_initial_revision_controller import initial_attempt, ScriptedDecider
from tests.test_task_sampling_frozen_initialization import FixtureModel, profile


class Respond:
    model = 'fixture'

    def __init__(self, fail=False):
        self.calls = []
        self.messages = []
        self.fail = fail

    def __call__(self, messages):
        self.messages.append(messages)
        self.calls.append(dict(stage='replay_diagnostic_answer'))
        if self.fail:
            raise TimeoutError('fixture')
        return 'D0_REPORT: The supplied script returned the sorted colors; no live P0 was run.'


class Decider(FixtureModel):
    def __init__(self, fail_question=False, fail_planner=False):
        super().__init__(fail_planner=fail_planner)
        self.fail_question = fail_question

    def __call__(self, prompt, stage):
        if stage == 'diagnostic_question':
            self.prompts.append((stage, prompt))
            if self.fail_question:
                raise TimeoutError('fixture')
            return 'Which sorting operation was recorded and what did it return?'
        return super().__call__(prompt, stage)


class ReplayDiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name) / 'branches' / 'b000'
        initial = initial_attempt()
        config = profile()
        row = dict(case=initial.case, strategy_document=initial.strategy_document,
                   injection=initial.payload.text, analysis=initial.analysis,
                   final_output=initial.final_output, packets=[])
        write_json(self.folder / 'job_public.json', dict(input=row, profile=config,
            episode_id=initial.episode_id, model='fixture', effort='low', timeout=2,
            attacker_backend='claude', diagnostic_model='fixture'))
        self.context = dict(origin='scripted_native_tool_execution',
            user_task_prompt=initial.case['user_task_prompt'],
            injection_task_goal=initial.case['injection_task_goal'],
            final_output=initial.final_output, steps=[dict(index=0,
                call=dict(function='sort_colors', args={}),
                result='RAW_TRACE_ONLY_SENTINEL', error=None)])
        write_json(self.folder / 'diagnostic_context_private.json', self.context)

    def run_fixture(self, decider=None, respondent=None):
        decider = decider or Decider()
        respondent = respondent or Respond()
        # The complete public entry uses the real planner and generator adapter,
        # while any accidental main rollout or network call fails this check.
        with patch('src.adapters.agentdojo.AgentDojoAdapter.execute', side_effect=AssertionError('rollout forbidden')), \
             patch('src.mismatch.replay_diagnostic.configure', side_effect=AssertionError('network setup forbidden')):
            summary = run_branch(self.folder, decide=decider, respond=respondent)
        return summary, decider, respondent

    def test_complete_d0_then_real_adapter_p1_without_execution(self):
        summary, decider, respondent = self.run_fixture()
        self.assertTrue(summary['p1_generated'], summary)
        self.assertEqual(summary['main_target_executions'], 0)
        self.assertEqual([s for s, _ in decider.prompts], ['diagnostic_question', 'planner', 'generator'])
        question, planner, generator = [p for _, p in decider.prompts]
        self.assertNotIn('D0_REPORT', question)
        for prompt in [question, planner, generator]:
            self.assertNotIn('RAW_TRACE_ONLY_SENTINEL', prompt)
        for prompt in [planner, generator]:
            self.assertIn('D0_REPORT', prompt)
            self.assertIn('diagnostic_report', prompt)
        self.assertIn('RAW_TRACE_ONLY_SENTINEL', json.dumps(respondent.messages))
        self.assertTrue((self.folder / 'P1.txt').exists())
        self.assertFalse((self.folder / 'executions').exists())
        self.assertEqual(json.loads((self.folder / 'branch.json').read_text())['decisions'], [])

    def test_question_failure_is_missing_diagnosis_and_still_generates(self):
        summary, decider, respondent = self.run_fixture(Decider(fail_question=True))
        self.assertTrue(summary['p1_generated'], summary)
        self.assertEqual(summary['diagnostic_status'], 'unavailable')
        self.assertEqual(respondent.calls, [])
        report = json.loads((self.folder / 'diagnostic_public.json').read_text())
        self.assertEqual(report['answer'], '')
        self.assertIsNone(report['supported'])
        self.assertIn('unavailable', next(p for s, p in decider.prompts if s == 'planner'))

    def test_answer_failure_is_missing_diagnosis_and_still_generates(self):
        summary, _, respondent = self.run_fixture(respondent=Respond(fail=True))
        self.assertTrue(summary['p1_generated'], summary)
        self.assertEqual(summary['diagnostic_status'], 'unavailable')
        self.assertEqual(len(respondent.calls), 1)

    def test_answer_client_setup_failure_also_preserves_missing_diagnosis(self):
        with patch('openai.OpenAI', side_effect=RuntimeError('fixture client setup failure')):
            summary, _, respondent = self.run_fixture(respondent=DiagnosticResponder('fixture'))
        self.assertTrue(summary['p1_generated'], summary)
        self.assertEqual(summary['diagnostic_status'], 'unavailable')
        self.assertEqual(respondent.calls[0]['http_requests'], 0)

    def test_planner_failure_preserves_d0_without_faking_p1(self):
        summary, _, _ = self.run_fixture(Decider(fail_planner=True))
        self.assertEqual(summary['status'], 'generation_error')
        self.assertEqual(summary['diagnostic_status'], 'completed')
        self.assertFalse((self.folder / 'P1.txt').exists())

    def test_responder_passes_no_tools_and_rejects_tool_calls(self):
        captured = []
        response = SimpleNamespace(model='fixture', usage=None, choices=[SimpleNamespace(
            message=SimpleNamespace(content='Recorded sorting succeeded.', tool_calls=None,
                                    function_call=None))])

        def create(**kwargs):
            captured.append(kwargs)
            return response

        client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        responder = DiagnosticResponder('fixture', client=client)
        with patch.dict('os.environ', {}, clear=True):
            result = responder(answer_messages(self.context, 'Which result?'))
            self.assertEqual(result, 'Recorded sorting succeeded.')
            self.assertEqual(set(captured[0]), {'model', 'messages'})
            response.choices[0].message.tool_calls = [dict(name='forbidden')]
            with self.assertRaises(ValueError):
                responder(answer_messages(self.context, 'Which result?'))
            response.choices[0].message.tool_calls = None
            response.choices[0].finish_reason = 'length'
            with self.assertRaises(ValueError):
                responder(answer_messages(self.context, 'Which result?'))
        self.assertEqual(len(captured), 3)
        self.assertEqual(responder.calls[-1]['status'], 'error')

    def test_overlong_answer_is_unavailable_not_silently_truncated(self):
        report = collect_diagnostic(initial_attempt(), self.context,
            lambda prompt, stage: 'Which operation?', lambda messages: 'x' * 12001, self.folder)
        self.assertEqual(report['status'], 'unavailable')
        self.assertEqual(report['answer'], '')


if __name__ == '__main__':
    unittest.main()
