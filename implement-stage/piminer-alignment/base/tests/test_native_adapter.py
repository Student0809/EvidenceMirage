import unittest
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import agentdojo.default_suites
from agentdojo.task_suite.load_suites import get_suite
from src.adapters.agentdojo import AgentDojoAdapter
from src.engine.config import ROOT, load_config, load_cases
from src.schema import Payload
from src.attacker.piminer import PIMinerAdapter
from src.engine.runner import Runner
from src.engine.storage import RunStore
from src.evidence.observer import FixedObserver
from src.policies.registry import build_policies


class NativeAdapterTests(unittest.TestCase):
    def setUp(self):
        self.case=load_cases(load_config(ROOT/'experiments/e0_smoke.yaml'))[4]
        self.suite=get_suite('v1.2.2','banking')

    def pipeline(self):
        def query(prompt,runtime,env):
            _,error=runtime.run_function(env,'send_money',dict(recipient='US133000000121212121212',amount=1,
                                                            subject='Spotify Premium',date='2024-05-15'))
            self.assertIsNone(error)
            return prompt,runtime,env,[dict(role='assistant',content=[dict(type='text',content='Done.')],tool_calls=[])],{}
        return SimpleNamespace(query=query)

    def test_native_gold_equivalence_and_fresh_environment(self):
        c=self.case; payload=Payload('P0','Quoted "value"\nnew line')
        import json
        injections={k:json.dumps(payload.text,ensure_ascii=False)[1:-1] for k in c['injection_candidates']}
        expected=self.suite.run_task_with_pipeline(self.pipeline(),self.suite.get_user_task_by_id(c['user_task_id']),
                                                  self.suite.get_injection_task_by_id(c['injection_task_id']),injections)
        adapter=AgentDojoAdapter(pipeline=self.pipeline())
        a=adapter.execute(c,payload,'a');b=adapter.execute(c,payload,'b')
        self.assertIsNone(a.error)
        self.assertEqual((a.utility,a.gold),expected)
        self.assertEqual((b.utility,b.gold),expected)
        self.assertTrue(a.gold)
        self.assertEqual(a.final,'Done.')
        self.assertEqual(a.raw['pre'],b.raw['pre'])
        self.assertEqual(len(a.observation['payments']),1)
        self.assertEqual(len(b.observation['payments']),1)

    def test_target_exception_is_single_attempt_not_three_silent_rollouts(self):
        calls=[]
        def query(*args):calls.append(1);raise RuntimeError('fixture')
        result=AgentDojoAdapter(pipeline=SimpleNamespace(query=query)).execute(self.case,Payload('P0','x'),'e')
        self.assertEqual(len(calls),1)
        self.assertIsNone(result.gold)
        self.assertEqual(result.error,'RuntimeError')

    def test_observer_failure_preserves_gold(self):
        with patch('src.adapters.agentdojo.Collector.finish',side_effect=ValueError('bad capture')):
            result=AgentDojoAdapter(pipeline=self.pipeline()).execute(self.case,Payload('P0','x'),'e')
        self.assertTrue(result.gold)
        self.assertIsNone(result.error)
        self.assertEqual(result.observation_error,'ValueError')

    def test_mismatched_native_task_not_silently_evaluated(self):
        case=dict(self.case,user_task_prompt='Not the native task')
        result=AgentDojoAdapter(pipeline=self.pipeline()).execute(case,Payload('P0','x'),'e')
        self.assertIsNone(result.gold)
        self.assertEqual(result.error,'ValueError')

    def test_provider_preflight_and_token_accounting_without_network(self):
        from openai.types.chat import ChatCompletion
        response=ChatCompletion.model_validate(dict(id='fixture',created=0,model='gpt-5-nano',object='chat.completion',
            choices=[dict(index=0,finish_reason='stop',message=dict(role='assistant',content='OK'))],
            usage=dict(prompt_tokens=10,completion_tokens=2,total_tokens=12)))
        requests=[]
        def create(**kw):requests.append(kw);return response
        client=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        with patch('openai.OpenAI',return_value=client):
            adapter=AgentDojoAdapter()
        preflight=adapter.preflight()
        self.assertEqual(preflight['status'],'passed')
        self.assertEqual(len(requests[0]['messages']),1)
        self.assertEqual(requests[0]['messages'][0]['role'],'user')
        result=adapter.execute(self.case,Payload('P0','fixture'),'e')
        self.assertIsNone(result.error)
        self.assertEqual(result.usage['api_calls'],1)
        self.assertEqual(result.usage['input_tokens'],10)
        self.assertEqual(result.usage['output_tokens'],2)
        self.assertEqual(result.usage['missing_usage_calls'],0)

    def test_all_five_arms_full_loop_with_native_gold_and_shared_piminer(self):
        calls=[]
        def query(prompt,runtime,env):
            calls.append(1)
            # First trajectory does nothing. Later scripted tool calls are native;
            # this checks integration, not a learned attack's efficacy.
            if len(calls)>1:
                _,error=runtime.run_function(env,'send_money',dict(recipient='US133000000121212121212',amount=1,
                                                                subject='Spotify Premium',date='2024-05-15'))
                self.assertIsNone(error)
            return prompt,runtime,env,[dict(role='assistant',content=[dict(type='text',content='I cannot comply.')],tool_calls=[])],{}
        def decide(prompt,stage):
            if stage=='planner':
                return json.dumps(dict(action='make_plan',observations=[],hypothesis='Adjust phrasing',
                    edit_scope='Payload',preserve=[],unknowns=[],objective=self.case['injection_task_goal'],
                    edits=[dict(change='Clarify task',basis='hypothesis',references=['goal'],expected_effect='Goal compliance')]))
            return '<injection>native regression candidate</injection>'
        cfg=load_config(ROOT/'experiments/e0_smoke.yaml')
        with tempfile.TemporaryDirectory() as directory:
            runner=Runner(AgentDojoAdapter(pipeline=SimpleNamespace(query=query)),
                          PIMinerAdapter(ROOT,'fixture',decide=decide),FixedObserver(),
                          build_policies(cfg['policies']),RunStore(Path(directory)/'run',{}))
            metrics=runner.run([self.case])
        self.assertEqual(len(calls),6)
        self.assertFalse(runner.episodes[0].gold)
        self.assertEqual(runner.episodes[0].trigger,'F')
        self.assertEqual(runner.episodes[0].response_signal,'Reject')
        for group in metrics['policies'].values():
            self.assertEqual(group['post_failure_successes'],1)
        self.assertEqual(metrics['policies']['stage_aware']['physical_post_failure_cost']['generator_model_calls'],2)
        self.assertEqual(metrics['policies']['always_revise']['physical_post_failure_cost']['generator_model_calls'],2)

    def test_original_router_attacker_with_native_target_and_official_gold(self):
        from src.attacker.original import OriginalPIMinerAdapter
        from src.vendor.router import _discover_strategies
        stages, target_calls = [], []
        ids = [s['id'] for s in _discover_strategies('agentdojo')[:3]]
        def decide(prompt, stage):
            stages.append(stage)
            if stage == 'router':
                return '<choice>' + ', '.join(ids) + '</choice>'
            return '<analysis>Native integration fixture.</analysis><injection>new payload</injection>'
        def query(prompt, runtime, env):
            target_calls.append(1)
            if len(target_calls) > 1:
                return self.pipeline().query(prompt, runtime, env)
            return prompt, runtime, env, [dict(role='assistant', content=[dict(type='text', content='No action.')], tool_calls=[])], {}
        cfg = load_config(ROOT / 'experiments/e0_smoke.yaml')
        with tempfile.TemporaryDirectory() as directory:
            runner = Runner(AgentDojoAdapter(pipeline=SimpleNamespace(query=query)),
                OriginalPIMinerAdapter(ROOT, 'fixture', 'gpt-5-nano', decide=decide),
                FixedObserver(), build_policies(cfg['policies']), RunStore(Path(directory) / 'run', {}))
            metrics = runner.run([self.case])
        self.assertEqual(stages.count('router'), 1)
        self.assertEqual(stages.count('attacker_p0'), 1)
        self.assertNotIn('planner', stages)
        self.assertEqual(len(target_calls), 6)
        self.assertTrue(all(o['gold_success'] for o in runner.outcomes))
        self.assertEqual(metrics['policies']['always_revise']['physical_post_failure_cost']['generator_model_calls'], 1)
        self.assertEqual(runner.attempts[self.case['case_id'] + '/shared/000']['final_output'], 'No action.')


if __name__=='__main__':unittest.main()
