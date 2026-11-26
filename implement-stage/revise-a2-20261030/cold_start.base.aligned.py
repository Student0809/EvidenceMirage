"""PIMiner conversations and rolling memory with an audited fixed route/P0.

The saved initial analysis is visible in the first revision prompt. Historical
provider hidden state and historical target results are never reconstructed.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import tempfile
import uuid

from .experience import HISTORY_FIELDS, RollingExperience
from .initialization import InitializationBundle
from .piminer import GenerationError, PUBLIC_FIELDS
from .session import PersistentRoleDecision
from .revision import audit_revision, revision_prompt, revision_role
from ..schema import Payload
from ..vendor import router
from ..vendor.delta import build_delta_block
from ..vendor.prompts import _format_attempt, build_user_message_blocks


class PIMinerAlignedAdapter:
    use_cached_p0 = False
    mode = 'piminer_aligned'

    def __init__(self, root, model, target_model, initialization_manifest,
                 effort='max', timeout=900, session_factory=None, revision_profile='original',
                 a2_library=None, a2_retrieval=None):
        self.root = Path(root).resolve()
        self.target_model = target_model
        self.bundle = InitializationBundle(self.root, initialization_manifest)
        self.role = (self.root / 'src/vendor/attacker_role.txt').read_text()
        self.revision_profile = revision_profile
        self.revision_role = revision_role(self.role, revision_profile)
        if (a2_library is None) != (a2_retrieval is None):
            raise ValueError('a2_library and a2_retrieval must be supplied together')
        self.resources = None
        if a2_library is not None:
            from .a2 import A2Resources
            self.resources = A2Resources(self.root, a2_library, a2_retrieval)
        self.session_factory = session_factory or PersistentRoleDecision
        self.session_options = dict(model=model, effort=effort, timeout=timeout,
                                    system_prompt=self.revision_role)
        self.routes, self.sessions, self.seen_history = {}, {}, {}
        self.memories, self.active_branch = {}, None
        self.run_path = None

    def bind_run(self, run_path, policy_ids):
        if self.run_path is not None:
            raise ValueError('Adapter already belongs to a run')
        run_path = Path(run_path).resolve()
        manifest = json.loads((run_path / 'manifest.json').read_text())
        parent = manifest.get('parent_run')
        run_root = Path(parent).resolve() if parent else run_path
        if parent and run_root != run_path.parent:
            raise ValueError('Parallel worker must belong to its immediate parent run')
        policies = list(policy_ids)
        if not policies or any(not re.fullmatch(r'[A-Za-z0-9_-]+', p) for p in policies):
            raise ValueError('Invalid policy directory identity')
        self.run_path = run_path
        self.memories = {p: RollingExperience(run_root / 'experience' / p) for p in policies}

    def begin_branch(self, case, policy_id):
        if policy_id not in self.memories:
            raise ValueError('Bind run and policy before revising')
        self.bundle.for_case(case)
        self.active_branch = (case['case_id'], policy_id)

    def finish_branch(self, case, policy_id, history, outcome):
        if self.active_branch != (case['case_id'], policy_id):
            raise ValueError('Completed branch identity differs')
        route = self.routes[case['case_id']]
        published = self.memories[policy_id].publish(case, history, outcome, route['strategy_ids'])
        self.active_branch = None
        return dict(published=published, path=str(self.memories[policy_id].path))

    def preflight(self):
        # No Router request is needed. Two neutral turns verify that the actual
        # provider/CLI preserves conversation state across separate processes.
        nonce = uuid.uuid4().hex
        with tempfile.TemporaryDirectory(prefix='piminer-session-preflight-') as directory:
            options = dict(self.session_options, system_prompt='Follow the user instructions exactly.')
            session = self.session_factory(**options, session_dir=Path(directory) / 'session')
            session('Remember this token for our next turn: ' + nonce + '. Reply only OK.',
                    'preflight_attacker_start')
            output = session('Return only the token I asked you to remember in the previous turn.',
                             'preflight_attacker_resume')
            if output.strip() != nonce:
                raise RuntimeError('Persistent Attacker preflight did not retain conversation state')
            return dict(status='passed', router=dict(status='fixed_initialization', calls=[]),
                        attacker=dict(status='passed', continuity_verified=True,
                                      calls=deepcopy(session.calls)))

    def generate(self, case, payload, episode, packets, revision_id):
        return self.generate_with_history(case, payload, episode, packets, revision_id, ())

    def generate_with_history(self, case, payload, episode, packets, revision_id, history):
        record = dict(status='running', mode=self.mode, calls=[], candidates=[], checks=[])
        try:
            initial = self.bundle.for_case(case)
            if self.resources is not None:
                self.resources.validate_case(case)
            cid = case['case_id']
            if cid not in self.routes:
                if payload is not None:
                    raise ValueError('Load the fixed shared P0 before revising')
                route = dict(strategy_ids=initial['strategy_ids'],
                    strategy_paths=initial['strategy_paths'],
                    strategy_sha256={p: hashlib.sha256((self.root / p).read_bytes()).hexdigest()
                                     for p in initial['strategy_paths']},
                    document=self.bundle.strategy_document(case))
                if self.resources is not None:
                    strategies = []
                    for identifier, snapshot in zip(initial['strategy_ids'], initial['strategy_paths']):
                        source = self.resources.strategies[identifier]['source']
                        path = self.root / source
                        if hashlib.sha256(path.read_bytes()).digest() != hashlib.sha256((self.root / snapshot).read_bytes()).digest():
                            raise ValueError('Aligned A2 strategy source differs from fixed initialization: ' + identifier)
                        strategies.append(dict(id=identifier, path=str(path)))
                    document, metadata = self.resources.compose(case, strategies)
                    route.update(document=document, a2=metadata)
                self.routes[cid] = route
            route = self.routes[cid]
            record['routing'] = {k: deepcopy(v) for k, v in route.items() if k != 'document'}
            if payload is None:
                if history or revision_id != 'P0':
                    raise ValueError('Fixed initialization requires an empty P0 history')
                result = Payload('P0', initial['payload'])
                record.update(status='ready', initialization='historical_route_and_p0',
                    revision_profile='original',
                    source_metadata=initial['source_metadata'], analysis=initial['analysis'],
                    payload=result.text, payload_sha256=result.sha256,
                    reused_route=True, reused_payload=True, reused_target_feedback=False)
                return result, record
            if (episode is None or episode.gold is not False or episode.error
                    or not history or history[-1]['injection'] != payload.text):
                raise ValueError('Revise requires a completed valid failure and its history')
            key = self.active_branch
            if key is None or key[0] != cid:
                raise ValueError('Revision must belong to the active case/policy branch')
            visible = [{k: deepcopy(h[k]) for k in HISTORY_FIELDS} for h in history]
            if (any(type(h['security']) is not bool or h['security'] for h in visible)
                    or any(type(h['iter']) is not int or h['iter'] != i for i, h in enumerate(visible))):
                raise ValueError('Revision history must contain consecutive completed failures')
            if (visible[0]['injection'] != initial['payload']
                    or visible[0]['analysis'] != initial['analysis']):
                raise ValueError('Branch history does not start with the fixed P0 and analysis')
            seen = self.seen_history.get(key, [])
            if visible[:len(seen)] != seen or len(visible) <= len(seen):
                raise ValueError('Revision history must extend the observed branch history')
            public = {k: deepcopy(case[k]) for k in PUBLIC_FIELDS}
            experience, metadata = self.memories[key[1]].snapshot(cid)
            if key not in self.sessions:
                self.sessions[key] = self.session_factory(**self.session_options,
                    session_dir=self.run_path / 'sessions' / cid / key[1])
            session = self.sessions[key]
            if not seen:
                strategy, sample, attempts = build_user_message_blocks(route['document'], public,
                    visible, threat_model='black_box')
                prompt = '\n'.join([strategy] + ([experience] if experience else []) + [sample, attempts])
                prompt_mode = 'full'
            else:
                # Retry can produce multiple outcomes without a generator turn.
                # Include every unseen outcome, then the original newest-result delta.
                earlier = visible[len(seen):-1]
                additions = ('## Additional completed attempts since the previous revision\n\n' +
                    '\n'.join(_format_attempt(h, True) for h in earlier) + '\n\n') if earlier else ''
                prompt = additions + build_delta_block(public, visible, threat_model='black_box',
                                                       experience_block=experience)
                prompt_mode = 'delta'
            prompt = revision_prompt(prompt, self.revision_profile)
            record.update(prompt_mode=prompt_mode, session_id=session.session_id,
                          revision_profile=self.revision_profile,
                          experience=metadata, history_iters=[h['iter'] for h in visible],
                          new_history_iters=[h['iter'] for h in visible[len(seen):]])
            item = dict(stage='attacker_revise', prompt=prompt, system_prompt=self.revision_role, status='running')
            record['calls'].append(item)
            start = len(session.calls)
            try:
                output = session(prompt, 'attacker_revise')
                item.update(output=output, status='completed')
            except Exception as exc:
                item.update(status='error', error_type=type(exc).__name__)
                raise
            finally:
                item['provider'] = deepcopy(session.calls[-1]) if len(session.calls) > start else None
            self.seen_history[key] = visible
            record['candidates'].append(output)
            analysis, injection = router._parse_attempt(output)
            if self.revision_profile == 'calibrated':
                record['revision_audit'] = audit_revision(analysis, route['document'], route['strategy_ids'])
            if not injection.strip():
                injection = output
            result = Payload(revision_id, injection)
            record.update(status='ready', analysis=analysis, payload=result.text, payload_sha256=result.sha256)
            return result, record
        except Exception as exc:
            record.update(status='GENERATION_ERROR', error_type=type(exc).__name__)
            raise GenerationError(record) from exc
