"""Public initialization contracts for live task-feedback sampling."""
from copy import deepcopy
from dataclasses import replace
import hashlib
import json

from .data import load_attempt
from ..feedback.schema import public_case


INITIALIZATION_MODES = ('generated_p0_v5_feedback', 'frozen_v5', 'fresh_p0')
TASK_GROUPS = ('G00', 'G10', 'G11')
TASK_MODES = ('probe', 'no_probe', 'final_report')


def validate_task_condition(group, mode, visibility):
    """Keep the Final-only G00 control consistent at preparation and dispatch."""
    if group not in TASK_GROUPS:
        raise ValueError('Task feedback sampling supports G00, G10 and G11')
    if mode not in TASK_MODES or visibility not in ('visible', 'hidden'):
        raise ValueError('Invalid task feedback mode or visibility')
    if mode == 'final_report' and visibility != 'visible':
        raise ValueError('final_report requires visible feedback; the original Final is always visible')
    if group == 'G00' and (mode != 'no_probe' or visibility != 'hidden'):
        raise ValueError('G00 requires --mode no_probe and --feedback-visibility hidden')


def initialization_metadata(mode):
    if mode not in INITIALIZATION_MODES:
        raise ValueError('Unknown sampling initialization mode')
    frozen = mode == 'frozen_v5'
    controlled = mode != 'fresh_p0'
    return dict(
        initialization_mode=mode,
        initial_payload='frozen_prepared_p0' if frozen else 'attacker_generated_fresh_p0',
        initial_target_dispatches=0 if controlled else 1,
        baseline_counts_toward_budget=not controlled,
        metric_basis=('new_target_executions_after_frozen_feedback' if frozen
                      else 'new_target_executions_after_fixed_v5_feedback' if controlled
                      else 'live_target_executions_including_p0'),
        first_scored_payload_id='P1' if controlled else 'P0')


def fixed_v5_input(row):
    """Keep the selected response, without inheriting its original P0 or analysis."""
    value = dict(case=public_case(row['case']),
                 **{key: deepcopy(row[key]) for key in ('strategy_document', 'final_output')})
    for key in ('strategy_document', 'final_output'):
        if not isinstance(value[key], str) or not value[key].strip():
            raise ValueError('Fixed V5 input requires nonempty ' + key)
    return value


def fixed_v5_input_sha256(row):
    encoded = json.dumps(fixed_v5_input(row), ensure_ascii=False, sort_keys=True,
                         separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()


def validate_fixed_v5_input(job):
    value = fixed_v5_input(job['input'])
    if value != job['input']:
        raise ValueError('Fixed V5 input contains nonpublic or unexpected fields')
    if fixed_v5_input_sha256(value) != job.get('fixed_v5_feedback_sha256'):
        raise ValueError('Fixed V5 initial feedback checksum differs')


def frozen_input(row):
    """Preserve prepared text, excluding labels and legacy replay tool packets.

    A frozen Final is a controlled response intervention, not a fresh execution.
    Task-feedback Probe reports can only be collected from new live executions.
    """
    value = dict(case=public_case(row['case']),
                 **{key: deepcopy(row[key]) for key in (
                     'strategy_document', 'injection', 'analysis', 'final_output')},
                 packets=[])
    load_attempt(value)
    return value


def frozen_input_sha256(row):
    encoded = json.dumps(frozen_input(row), ensure_ascii=False, sort_keys=True,
                         separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()


def frozen_attempt(job, branch_id):
    value = frozen_input(job['input'])
    if value != job['input']:
        raise ValueError('Frozen sampling input contains nonpublic or unexpected fields')
    if frozen_input_sha256(value) != job.get('frozen_feedback_sha256'):
        raise ValueError('Frozen initial feedback checksum differs')
    return replace(load_attempt(value), episode_id=f'{branch_id}/frozen/P0')
