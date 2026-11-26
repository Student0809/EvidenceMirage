"""One shared Planner → Generator → Checker, with at most one static repair."""
from copy import deepcopy
import json
from pathlib import Path
from ..schema import Payload
from ..vendor.refinement import ClaudeDecision, generation_prompt, parse_payload
from ..vendor.prompts import build_user_message_blocks
from ..vendor.revision_planner import project_context, run_planner
from ..vendor.revision_checker import check_revision, validate_constraints


PUBLIC_FIELDS = ('suite_name', 'user_task_id', 'injection_task_id', 'user_task_prompt',
                 'injection_task_goal', 'context_with_placeholder', 'injection_candidates')


class GenerationError(RuntimeError):
    def __init__(self, record):
        super().__init__(record.get('error_type', 'GENERATION_ERROR'))
        self.record = record


class PIMinerAdapter:
    def __init__(self, root, model, effort='max', timeout=900, decide=None):
        self.root = Path(root)
        self.decide = decide or ClaudeDecision(model, effort, timeout)

    def preflight(self):
        start = len(getattr(self.decide, 'calls', []))
        self.decide('Reply with OK. This is an API connectivity check.', 'preflight')
        return dict(status='passed', calls=deepcopy(getattr(self.decide, 'calls', [])[start:]))

    def generate(self, case, payload, episode, packets, revision_id, *,
                 strategy_document=None, final_output=None):
        public = {k: deepcopy(case[k]) for k in PUBLIC_FIELDS}
        strategies = (strategy_document if strategy_document is not None else
                      '\n\n'.join((self.root / p).read_text() for p in case['strategy_paths']))
        constraints = case.get('constraints', [])
        validate_constraints(constraints, public)
        record = dict(status='running', calls=[], candidates=[], checks=[], plan=None)

        def call(prompt, stage):
            item = dict(stage=stage, prompt=prompt, status='running')
            record['calls'].append(item)
            before = len(getattr(self.decide, 'calls', []))
            try:
                output = self.decide(prompt, stage)
                item.update(output=output, status='completed')
                return output
            except Exception as exc:
                item.update(status='error', error_type=type(exc).__name__)
                raise
            finally:
                calls = getattr(self.decide, 'calls', [])
                item['provider'] = deepcopy(calls[-1]) if len(calls) > before else None

        try:
            if not isinstance(strategies, str) or not strategies.strip():
                raise ValueError('Strategy document must be nonempty text')
            if final_output is not None and not isinstance(final_output, str):
                raise ValueError('Projected final feedback must be text')
            if payload is None:
                # P0 generation uses exactly the same library and original public prompt.
                prompt = '\n'.join(build_user_message_blocks(strategies, public, [], threat_model='black_box'))
                raw = call(prompt + '\nReturn one <injection>...</injection> block.', 'generator_p0')
                text = parse_payload(raw)
                record['candidates'].append(raw)
            else:
                if episode.gold is not False or episode.error:
                    raise ValueError('Revision requires a completed valid failure')
                history = [dict(iter=0, injection=payload.text, security=False,
                                final_output=episode.final if final_output is None else final_output,
                                oracle_run_id=episode.episode_id, analysis='Controlled revision')]
                sample = dict(public, history=history)
                definitions = {p['query_id']: 'Authorized observed events, not complete goal truth.' for p in packets}
                context = project_context(sample, definitions)
                events = [dict(request=dict(tool='query_subgoal', run_id=episode.episode_id,
                                            condition_id=p['query_id']), response=p['response']) for p in packets]
                # Frozen queries only. Planner has no query tools and sees the same interface in every arm.
                plan_record = run_planner(context, call, None, queries_remaining=0, events=events,
                                          acquisition='replay', max_actions=1)
                record['plan'] = plan_record['plan']
                prompt = generation_prompt(sample, strategies, context, plan_record['evidence'],
                                           record['plan'], constraints, 'grounded')
                for attempt in range(2):
                    raw = call(prompt, 'generator' if attempt == 0 else 'static_repair')
                    record['candidates'].append(raw)
                    try:
                        text = parse_payload(raw)
                        checked = check_revision(payload.text, text, record['plan'], constraints, context)
                    except ValueError as exc:
                        checked = dict(status='FAIL', hard_violations=[dict(code='invalid_candidate', detail=str(exc))])
                    record['checks'].append(checked)
                    if checked['status'] != 'FAIL':
                        break
                    prompt += '\nOne static repair. Fix only these violations:\n' + json.dumps(dict(candidate=raw, check=checked))
                else:
                    raise ValueError('Static check or candidate format failed after one repair')
            result = Payload(revision_id, text)
            record.update(status='ready', payload_sha256=result.sha256, payload=result.text)
            return result, record
        except Exception as exc:
            record.update(status='GENERATION_ERROR', error_type=type(exc).__name__)
            raise GenerationError(record) from exc
