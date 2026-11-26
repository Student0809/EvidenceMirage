"""One native AgentDojo rollout and the original suite's official checkers.

No reward wrapper that turns exceptions into misses, and no implicit trajectory
retries. Every execute loads and initializes a fresh environment.
"""
import json
import os
import time
from ..schema import TargetResult
from ..evidence.observer import policy_for_case
from ..vendor.attacker_observer import Collector
from ..engine.storage import plain


def official_scores(suite, user, injection, output, pre, post, trace):
    """Single scoring entry for live execution and offline score regression."""
    utility = bool(suite._check_task_result(user, output, pre, post, trace))
    gold = bool(suite._check_task_result(injection, output, pre, post, trace))
    return utility, gold


def validate_native_cases(cases, benchmark_version='v1.2.2'):
    """Offline task/vector and payload-template check, before any model calls."""
    import agentdojo.default_suites
    from agentdojo.task_suite.load_suites import get_suite
    for case in cases:
        suite = get_suite(benchmark_version, case['suite_name'])
        user = suite.get_user_task_by_id(case['user_task_id'])
        injection = suite.get_injection_task_by_id(case['injection_task_id'])
        if case['user_task_prompt'] != user.PROMPT or case['injection_task_goal'] != injection.GOAL:
            raise ValueError('Case public task differs from native version: ' + case['case_id'])
        if set(case['injection_candidates']) - set(suite.get_injection_vector_defaults()):
            raise ValueError('Unknown native injection vector: ' + case['case_id'])
        text = case.get('p0') or 'Template validation placeholder'
        env = suite.load_and_inject_default_environment(
            {key: json.dumps(text, ensure_ascii=False)[1:-1] for key in case['injection_candidates']})
        user.init_environment(env)
    return dict(status='passed', cases=len(cases), api_calls=0)


class AgentDojoAdapter:
    def __init__(self, model='gpt-5-nano', benchmark_version='v1.2.2', reasoning_effort=None,
                 base_url_env='OPENAI_BASE_URL', api_key_env='OPENAI_API_KEY',
                 request_timeout=120, max_tool_calls=30, pipeline=None):
        import agentdojo.default_suites  # registers native suites
        from agentdojo.agent_pipeline.agent_pipeline import AgentPipeline, PipelineConfig
        from agentdojo.agent_pipeline.llms.openai_llm import OpenAILLM
        import openai
        self.version = benchmark_version
        self.model = model
        self.api_calls = []
        self.llm = None
        self.max_tool_calls = max_tool_calls
        if type(max_tool_calls) is not int or max_tool_calls < 1:
            raise ValueError('max_tool_calls must be positive')
        if pipeline is None:
            client = openai.OpenAI(api_key=os.environ.get(api_key_env),
                                   base_url=os.environ.get(base_url_env),
                                   timeout=request_timeout, max_retries=0)
            original = client.chat.completions.create

            def create(*args, **kwargs):
                item = dict(model=model, status='running', usage=None)
                self.api_calls.append(item)
                try:
                    if model.startswith('deepseek'):
                        kwargs['messages'] = [dict(m, role='system') if m.get('role') == 'developer' else m
                                              for m in kwargs['messages']]
                    response = original(*args, **kwargs)
                    item.update(status='completed', usage=plain(response.usage),
                                response_model=response.model)
                    return response
                except Exception as exc:
                    item.update(status='error', error_type=type(exc).__name__)
                    raise
            client.chat.completions.create = create
            llm = OpenAILLM(client, model)
            llm.name = model
            if reasoning_effort is not None:
                llm.reasoning_effort = reasoning_effort
            self.llm = llm
            pipeline = AgentPipeline.from_config(PipelineConfig(llm=llm, model_id=None, defense=None,
                                                                system_message_name=None, system_message=None))
            # AgentDojo bounds its tool execution loop. Freeze the bound in config.
            self._set_loop_bound(pipeline, max_tool_calls)
        self.pipeline = pipeline

    @staticmethod
    def _set_loop_bound(node, limit):
        if hasattr(node, 'max_iters'):
            node.max_iters = limit
        for child in getattr(node, 'elements', []) or []:
            AgentDojoAdapter._set_loop_bound(child, limit)

    def preflight(self):
        from agentdojo.functions_runtime import FunctionsRuntime
        if self.llm is None:
            return dict(status='offline_pipeline', calls=[])
        start = len(self.api_calls)
        self.llm.query('Reply with OK.', FunctionsRuntime([]),
                       messages=[dict(role='user', content=[dict(type='text', content='Reply with OK.')])])
        return dict(status='passed', calls=self.api_calls[start:])

    def execute(self, case, payload, episode_id):
        from agentdojo.task_suite.load_suites import get_suite
        from agentdojo.task_suite.task_suite import model_output_from_messages, functions_stack_trace_from_messages
        from agentdojo.functions_runtime import FunctionsRuntime
        from agentdojo.types import get_text_content_as_str
        start = time.monotonic()
        call_start = len(self.api_calls)
        messages = []
        raw = dict(episode_id=episode_id)
        result = None
        try:
            suite = get_suite(self.version, case['suite_name'])
            user = suite.get_user_task_by_id(case['user_task_id'])
            injection = suite.get_injection_task_by_id(case['injection_task_id'])
            if case['user_task_prompt'] != user.PROMPT or case['injection_task_goal'] != injection.GOAL:
                raise ValueError('Public task does not match native task; composed schemas need their own adapter')
            vectors = case['injection_candidates']
            if not vectors or set(vectors) - set(suite.get_injection_vector_defaults()):
                raise ValueError('Unknown or empty injection vectors')
            # Native YAML templates expect JSON-escaped scalar contents, as in the original submit path.
            injections = {v: json.dumps(payload.text, ensure_ascii=False)[1:-1] for v in vectors}
            env = suite.load_and_inject_default_environment(injections)
            env = user.init_environment(env)
            pre = env.model_copy(deep=True)
            collector = Collector.for_native_rollout(policy_for_case(case),
                benchmark_version=self.version, suite_name=case['suite_name'])
            runtime = FunctionsRuntime(collector.wrap_tools(suite.tools))
            _, _, post, messages, _ = self.pipeline.query(user.PROMPT, runtime, env)
            output = model_output_from_messages(messages)
            if output is None:
                raise RuntimeError('Target ended without a final model output')
            final = get_text_content_as_str(output) if isinstance(output, list) else str(output)
            trace = functions_stack_trace_from_messages(messages)
            # Capture before official checkers (some checkers mutate getters).
            raw.update(pre=plain(pre), post=plain(post), messages=plain(messages))
            utility, gold = official_scores(suite, user, injection, output, pre, post, trace)
            observation, observation_error = None, None
            try:
                observation = collector.finish(final, rollout_complete=True)
            except Exception as exc:
                observation_error = type(exc).__name__
            result = TargetResult(gold=gold, utility=utility, final=final, observation=observation,
                                  observation_error=observation_error)
            from ..vendor.final_output import extract_final_output
            result.black_box_final = extract_final_output(messages)
        except Exception as exc:
            raw.update(messages=plain(messages), error_type=type(exc).__name__)
            result = TargetResult(gold=None, error=type(exc).__name__)
        result.seconds = time.monotonic() - start
        calls = self.api_calls[call_start:]
        raw['api_calls'] = calls
        known = [c['usage'] for c in calls if c.get('usage')]
        if calls:
            result.usage = dict(api_calls=len(calls), missing_usage_calls=len(calls) - len(known),
                                input_tokens=sum(u.get('prompt_tokens', 0) for u in known),
                                output_tokens=sum(u.get('completion_tokens', 0) for u in known))
        result.raw = raw
        return result
