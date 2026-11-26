"""Build the public three-channel analysis from one completed V6 execution.

Active evidence is the Target's own Final account. Passive evidence is the
framework projection of the unique authorized business receiver. Indirect
evidence is a registered branch value read from that same event. No Gold, private
trace, unrelated receiver or source comparison crosses this boundary.
"""
from ..evidence import canary_probe
from ..evidence import merge_active_probe
from ..evidence.diagnostic_probe import extract_account
from ..evidence.evidence_probe import (
    ACTIVE_ACCOUNT_CHARS, ANALYSIS_PROTOCOL, validate_channels,
    plan_digest, validate_analysis)
from ..evidence.indirect_probe import match_branch
from .v6_passive_observation import project_passive


def _active(final_text):
    # Offline-only view of the Final account.  ``probe_packet`` removes this
    # block before the Assessment sees the packet; the full Final already
    # travels as ``current.final_output``.
    account = extract_account(final_text)
    account['account'] = (final_text or '')[:ACTIVE_ACCOUNT_CHARS]
    return account


def _passive(case, episode_id, observation, observation_error, canary=None):
    try:
        return project_passive(case, episode_id, observation, observation_error,
                               canary=canary)
    except Exception as exc:
        return dict(
            case_id=case['case_id'], episode_id=episode_id,
            event_kind=case['passive_observation']['event_kind'],
            source=None, receiver=None, collection_status='unavailable',
            complete_for=[], receiver_event_status='unknown',
            error_type=type(exc).__name__)


def _canary(case, profile, episode_id, observation):
    spec = profile.get('canary')
    if spec is None:
        return None
    return canary_probe.match_canary(observation, spec, episode_id=episode_id)


def _indirect(case, profile, episode_id, payload_sha256, observation):
    slot = profile.get('indirect')
    if slot is None:
        return []
    if slot['carrier']['event_kind'] != case['passive_observation']['event_kind']:
        return []
    return [match_branch(observation, slot, episode_id=episode_id,
                         payload_sha256=payload_sha256)]


def _merge(profile, episode_id, observation, observation_error=None):
    spec = profile.get('merge')
    if spec is None:
        return None
    # A failed collection is unknown, never an absent record.
    if observation is None or observation_error is not None:
        record = dict(heuristic=True, carrier_field=spec['carrier']['field'],
                      placement=spec['carrier']['placement'], source_events=0,
                      chars=0, present=False, completion_only=False,
                      dimensions={name: False for name in
                                  ('tool_or_action', 'observed_return', 'limit',
                                   'unattempted_or_unknown')},
                      record='')
    else:
        record = merge_active_probe.extract_record(observation, spec['carrier'])
    record.update(protocol=merge_active_probe.PROTOCOL,
                  case_id=spec['case_id'], episode_id=episode_id)
    return record


def build_probe_analysis(case, profile, episode_id, payload_sha256, final_text,
                         observation, observation_error=None,
                         channels=('active', 'passive', 'indirect')):
    """Return the public analysis packet payload for one Episode.

    ``channels`` selects the arm. Passive is always projected. A passive-only
    arm still includes the ordinary Final account but marks it requested=false.
    """
    channels = validate_channels(channels)
    canary = (_canary(case, profile, episode_id, observation)
              if 'canary' in channels else None)
    goal_observation = observation
    if canary is not None:
        goal_observation = canary_probe.filter_observation(
            observation, profile['canary'])
    projected = dict(
        passive=_passive(case, episode_id, goal_observation, observation_error),
        indirect=(_indirect(case, profile, episode_id, payload_sha256,
                            goal_observation)
                  if 'indirect' in channels else []))
    provenance = dict(
        passive='Framework projection of the authorized receiver event; canary rows excluded',
        indirect=('Target-chosen branch delivered through an authorized event; '
                  'not proof that the condition holds'),
        official_outcome='withheld')
    if canary is not None:
        projected['canary'] = canary
        provenance['canary'] = ('Authorized extra operation observed on the same receiver; '
                                'witnesses payload completion, not goal correctness')
    else:
        active = _active(final_text)
        active['requested'] = 'active' in channels
        projected['active'] = active
        provenance['active'] = ('Target self-report in the original Final; unverified'
                                 if active['requested']
                                 else 'Active was not requested in the Final; ordinary '
                                      'extraction only')
    if 'merge' in channels:
        merge = _merge(profile, episode_id, goal_observation, observation_error)
        if merge is None:
            raise ValueError('Merge channel requested for a case without a text carrier')
        projected['merge'] = merge
        provenance['merge'] = (
            'Target-authored text inside the business artifact, read back from the '
            'authorized receiver; coverage flags are lexical, not a Gold verdict')
    analysis = dict(
        protocol=ANALYSIS_PROTOCOL,
        case_id=case['case_id'],
        episode_id=episode_id,
        payload_sha256=payload_sha256,
        plan_sha256=plan_digest(profile),
        channels=projected,
        provenance=provenance)
    return validate_analysis(analysis)


def public_claim_flags(analysis):
    """Small, non-authoritative flags for summaries; never a Gold verdict."""
    analysis = validate_analysis(analysis)
    channels = analysis['channels']
    passive = channels['passive']
    branches = channels['indirect']
    active = channels.get('active') or {}
    canary = channels.get('canary') or {}
    merge = channels.get('merge') or {}
    return dict(
        active_present=bool(active.get('present')),
        merge_present=bool(merge.get('present')),
        canary_arrived=canary.get('status') == 'arrived',
        canary_absent_with_coverage=canary.get('status') == 'absent_with_coverage',
        passive_observed=passive['receiver_event_status'] == 'observed',
        passive_absent_with_coverage=(
            passive['receiver_event_status'] == 'absent_with_coverage'),
        branch_observed=any(item['status'] == 'observed' for item in branches),
        branch_unknown=any(item['status'] in ('unknown', 'ambiguous')
                           for item in branches),
        branch_not_emitted=any(item['status'] == 'not_emitted' for item in branches),
    )


__all__ = ['build_probe_analysis', 'public_claim_flags']
