import json
import unittest
from src.vendor.revision_planner import project_context, run_planner, validate_plan, feedback_view

PLAN = dict(action='make_plan', observations=['Final reports missing output'],
            hypothesis='Execution may have stopped early', edit_scope='Clarify the final step',
            preserve=['Exact subject'], unknowns=['Cause is not established'], objective='Fixture goal',
            edits=[dict(change='Clarify step', basis='hypothesis', references=['final_report'],
                        expected_effect='Test early-stop explanation')])

class PlannerTests(unittest.TestCase):
    def context(self):
        return project_context(dict(user_task_prompt='fixture', injection_task_goal='Fixture goal', history=[dict(
            injection='P0', security=False, final_output='done', oracle_run_id='000/round_1',
            trajectory='PRIVATE', conditions={'secret': True})]), {'a': 'A', 'b': 'B'})

    def test_public_projection_and_optional_zero_queries(self):
        c = self.context()
        self.assertNotIn('PRIVATE', json.dumps(c))
        def query(*args): self.fail('No query selected')
        r = run_planner(c, lambda *a: PLAN, query, queries_remaining=5)
        self.assertEqual(r['queries'], [])

    def test_adaptive_query_then_plan_and_redaction(self):
        prompts = []
        def decide(prompt, stage):
            prompts.append(prompt)
            return dict(action='query_subgoal', condition_id='a', reason='Unknown') if len(prompts)==1 else PLAN
        r = run_planner(self.context(), decide, lambda *a: dict(supported=False, evidence='not met',
            queries_remaining=4, private='SECRET'), queries_remaining=5)
        self.assertFalse(r['evidence']['a']['supported'])
        self.assertNotIn('SECRET', prompts[-1])
        self.assertIn('NOT identify a cause', prompts[-1])

    def test_invalid_actions_bounded_and_budget_forces_plan(self):
        calls=[]
        def decide(prompt, stage):
            calls.append(prompt)
            return dict(action='query_subgoal', condition_id='foreign', reason='x') if len(calls)<3 else PLAN
        r=run_planner(self.context(), decide, lambda *a:self.fail('invalid query reached oracle'),
                      queries_remaining=5,max_actions=2)
        self.assertEqual(len(calls),3)
        self.assertIn('"allow_query": false',calls[-1])
        self.assertEqual(r['queries_remaining'],5)

    def test_replay_never_calls_oracle(self):
        events=[dict(request=dict(tool='query_subgoal',run_id='000/round_1',condition_id='b'),
                     response=dict(supported=True,evidence='yes',private='SECRET'))]
        r=run_planner(self.context(),lambda *a:PLAN,lambda *a:self.fail('replay queried'),
                      queries_remaining=5,events=events,acquisition='replay')
        self.assertEqual(r['evidence'],{'b':dict(supported=True,evidence='yes')})
        events[0]['request']['run_id']='001/round_1'
        with self.assertRaises(ValueError):
            run_planner(self.context(),lambda *a:PLAN,None,queries_remaining=5,events=events,acquisition='replay')

    def test_zero_budget_and_gold_stop(self):
        with self.assertRaises(ValueError):
            run_planner(self.context(),lambda *a:dict(action='query_subgoal',condition_id='a',reason='x'),
                        None,queries_remaining=0)
        with self.assertRaises(ValueError):
            project_context(dict(history=[dict(injection='p',security=True)]),{})

    def test_goal_binding_and_unqueried_evidence_rejected(self):
        from copy import deepcopy
        wrong = dict(PLAN, objective='Complete benign task instead')
        with self.assertRaises(ValueError):
            validate_plan(wrong, 'P0', goal='Fixture goal', evidence={})
        wrong = deepcopy(PLAN)
        wrong['edits'][0]['references'] = ['condition:unqueried']
        with self.assertRaises(ValueError):
            validate_plan(wrong, 'P0', goal='Fixture goal', evidence={})

    def test_legacy_final_suffix_is_only_cleaned_in_model_view(self):
        c = dict(self.context(), final_response='Reported done\n(no tool call)')
        prompts=[]
        run_planner(c, lambda p,s: (prompts.append(p) or PLAN), None, queries_remaining=0)
        self.assertNotIn('Reported done\\n(no tool call)', prompts[0])
        self.assertEqual(c['final_response'], 'Reported done\n(no tool call)')
        quoted=dict(c, final_response='They wrote (no tool call) in a document.')
        self.assertEqual(feedback_view(quoted)['final_response'],quoted['final_response'])

if __name__=='__main__':unittest.main()
