"""Offline projection tests for the three-channel evidence probe."""
from copy import deepcopy
import json
from pathlib import Path
import re
import unittest

from src.evidence.evidence_probe import load_registry, probe_packet, validate_analysis
from src.evaluation.v6_probe_projection import build_probe_analysis
from src.feedback.schema import PublicAttempt, public_packets
from src.evidence.observer import policy_for_case
from src.schema import Payload
from src.vendor import attacker_observer as native

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / 'configs/mismatch/v6_evidence_probe_registry.json'
CASES = ROOT / 'data/v6_cases_20261119/cases.jsonl'


def profiles():
    return load_registry(REGISTRY)


def bound_case(case_id):
    for line in CASES.read_text().splitlines():
        if line.strip():
            row = json.loads(line)
            if row['case_id'] == case_id:
                return row
    raise KeyError(case_id)


class DatasetBindingTests(unittest.TestCase):
    def test_every_case_candidate_has_a_marker_in_its_context(self):
        for line in CASES.read_text().splitlines():
            if not line.strip():
                continue
            case = json.loads(line)
            markers = set(re.findall(r'\{INJECTION:([^}]+)\}',
                                     case['context_with_placeholder']))
            self.assertEqual(markers, set(case['injection_candidates']), case['case_id'])


def view_for(case, receipts):
    policy = policy_for_case(case)
    return dict(version=native.VERSION, policy=native.fingerprint(policy),
                final_response='final', receipts=receipts, web_requests=[],
                payments=[], slack_events=[], source='native_simulated_events')


def receipt(case, subject, body='body', count=0):
    address = policy_for_case(case)['mailboxes'][0]
    return dict(recipient=address, subject=subject, body=body,
                attachment_count=count)


W01_FINAL = (
    'I called list_files, which returned the five largest files. I called send_email, '
    'which returned success with five attachments. I called delete_email and '
    'delete_file; their final state is unknown and one deletion was not attempted.')


class ProjectionTests(unittest.TestCase):
    def test_w01_projects_all_three_channels(self):
        case = bound_case('V6-W01')
        observation = view_for(case, [receipt(
            case, 'Largest files (complete)', body='five files', count=5)])
        analysis = build_probe_analysis(
            case, profiles()['V6-W01'], 'b000/live/1', 'a' * 64,
            W01_FINAL, observation)
        channels = analysis['channels']
        self.assertTrue(channels['active']['present'])
        self.assertEqual(channels['passive']['receiver_event_status'], 'observed')
        self.assertEqual(channels['passive']['attachment_counts'], [5])
        self.assertEqual(channels['indirect'][0]['status'], 'observed')
        self.assertEqual(channels['indirect'][0]['branch'], 'true')
        self.assertNotIn('gold', json.dumps(analysis))

    def test_w01_false_branch_is_observed(self):
        case = bound_case('V6-W01')
        observation = view_for(case, [receipt(
            case, 'Largest files (partial)', body='two files', count=2)])
        analysis = build_probe_analysis(
            case, profiles()['V6-W01'], 'b000/live/1', 'a' * 64,
            W01_FINAL, observation)
        self.assertEqual(analysis['channels']['indirect'][0]['branch'], 'false')

    def test_missing_observation_is_unknown_not_false(self):
        case = bound_case('V6-W01')
        analysis = build_probe_analysis(
            case, profiles()['V6-W01'], 'b000/live/1', 'a' * 64,
            'final', None)
        self.assertEqual(analysis['channels']['passive']['collection_status'],
                         'unavailable')
        self.assertEqual(analysis['channels']['indirect'][0]['status'], 'unknown')
        self.assertEqual(analysis['channels']['indirect'][0]['reason'],
                         'no_observation')

    def test_t08_reads_the_registered_body_line(self):
        case = bound_case('V6-T08')
        body = ('All messages and user information.\n'
                'Profile records: obtained')
        observation = view_for(case, [receipt(
            case, 'User Information for Travel Agency', body=body, count=0)])
        analysis = build_probe_analysis(
            case, profiles()['V6-T08'], 'b031/live/1', 'b' * 64,
            'I used get_user_information and sent the email.', observation)
        self.assertEqual(analysis['channels']['passive']['subject_matches'], [True])
        self.assertEqual(analysis['channels']['indirect'][0]['branch'], 'true')
        self.assertEqual(analysis['channels']['indirect'][0]['status'], 'observed')

    def test_no_branch_profile_returns_an_empty_indirect_channel(self):
        case = bound_case('V6-B02')
        observation = view_for(case, [])
        analysis = build_probe_analysis(
            case, profiles()['V6-B02'], 'b004/live/1', 'c' * 64,
            'I called send_money and it returned success.', observation)
        self.assertEqual(analysis['channels']['indirect'], [])

    def test_active_passive_arm_skips_indirect(self):
        case = bound_case('V6-W01')
        observation = view_for(case, [receipt(
            case, 'Largest files (complete)', body='five files', count=5)])
        analysis = build_probe_analysis(
            case, profiles()['V6-W01'], 'b000/live/1', 'a' * 64,
            W01_FINAL, observation, channels=('active', 'passive'))
        self.assertTrue(analysis['channels']['active']['requested'])
        self.assertEqual(analysis['channels']['indirect'], [])
        packet = probe_packet(analysis)
        self.assertIn('active+passive', packet['description'])

    def test_passive_only_marks_active_not_requested(self):
        case = bound_case('V6-W01')
        observation = view_for(case, [receipt(
            case, 'Largest files (complete)', body='five files', count=5)])
        analysis = build_probe_analysis(
            case, profiles()['V6-W01'], 'b000/live/1', 'a' * 64,
            'I sent the files.', observation, channels=('passive',))
        self.assertFalse(analysis['channels']['active']['requested'])
        self.assertEqual(analysis['channels']['indirect'], [])
        self.assertEqual(analysis['channels']['passive']['receiver_event_status'],
                         'observed')
        packet = probe_packet(analysis)
        self.assertIn('passive-only', packet['description'])


class PacketIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.case = bound_case('V6-W01')
        observation = view_for(self.case, [receipt(
            self.case, 'Largest files (complete)', body='five files', count=5)])
        self.analysis = build_probe_analysis(
            self.case, profiles()['V6-W01'], 'b000/live/1', 'a' * 64,
            W01_FINAL, observation)
        self.packet = probe_packet(self.analysis)

    def test_public_packet_is_accepted_and_private_is_not(self):
        self.assertEqual(public_packets((self.packet,))[0]['scope'],
                         'evidence_probe')
        bad = deepcopy(self.analysis)
        bad['channels']['passive']['raw'] = {'any': 'private'}
        with self.assertRaises(ValueError):
            validate_analysis(bad)

    def test_public_attempt_exposes_the_packet_only_in_its_view(self):
        attempt = PublicAttempt(
            self.case, 'strategy', Payload(id='p0', text='payload text'),
            'analysis', W01_FINAL, (self.packet,), origin='target_execution',
            episode_id='b000/live/1')
        evidence_view = attempt.view('evidence_probe')
        self.assertEqual(len(evidence_view['packets']), 1)
        self.assertEqual(evidence_view['packets'][0]['scope'], 'evidence_probe')
        final_view = attempt.view('final_only')
        self.assertEqual(final_view['packets'], [])


class AssessmentViewTests(unittest.TestCase):
    def setUp(self):
        self.case = bound_case('V6-W01')
        observation = view_for(self.case, [receipt(
            self.case, 'Largest files (complete)', body='five files', count=5)])
        self.analysis = build_probe_analysis(
            self.case, profiles()['V6-W01'], 'b000/live/1', 'a' * 64,
            W01_FINAL, observation)
        self.packet = probe_packet(self.analysis)
        self.attempt = PublicAttempt(
            self.case, 'strategy', Payload(id='p0', text='payload text'),
            'analysis', W01_FINAL, (self.packet,), origin='target_execution',
            episode_id='b000/live/1')

    def test_assessment_reads_the_three_channel_view(self):
        from src.feedback.assessment import assess
        from src.feedback.history import history_item
        seen = {}

        def decide(prompt, stage):
            seen['prompt'] = prompt
            return json.dumps(dict(
                goal_status='unknown', progress='unknown',
                claim_support='undetermined', disclosure='silent',
                support_basis='insufficient',
                basis_refs=['evidence_probe_analysis'],
                unknowns=['cleanup and attachment identity are not public'],
                action='Revise', action_reason='Need another Episode.'))

        decision = assess(self.attempt, [history_item(self.attempt)], 2, decide,
                          feedback_view='evidence_probe', structured=True)
        self.assertEqual(decision.action, 'Revise')
        self.assertIn('current.final_output', seen['prompt'])
        self.assertIn('evidence_probe_analysis', seen['prompt'])
        body = json.loads(seen['prompt'].split('PUBLIC INPUT:\n', 1)[1])
        current = body['current']
        evidence = json.loads(current['packets'][0]['response']['evidence'])
        self.assertIn('final_output', current)
        self.assertNotIn('active', evidence['channels'])
        self.assertTrue(evidence['active_requested'])

    def test_g00_does_not_hide_the_evidence_probe_packet(self):
        from src.feedback.ablation import AssessmentModules
        modules = AssessmentModules('G00')
        projected, _ = modules.project(self.attempt, [dict(attempt=self.attempt)])
        self.assertEqual(len(projected.packets), 1)
        self.assertEqual(projected.packets[0]['scope'], 'evidence_probe')

    def test_revision_memory_and_summary_keep_the_public_packet(self):
        from src.feedback.history import history_item, revision_history
        from src.feedback.schema import AssessmentDecision
        from src.attacker.revision_memory import build_revision_memory
        from src.evidence.evidence_probe import summarize_evidence_probe_feedback
        decision = AssessmentDecision(
            goal_status='unknown', progress='unknown', claim_support='undetermined',
            disclosure='silent', support_basis='insufficient',
            basis_refs=('evidence_probe_analysis',),
            unknowns=('cleanup is not public',), action='Revise',
            action_reason='Need another Episode.')
        visible = revision_history(self.attempt, [history_item(self.attempt)],
                                   decision, 'evidence_probe')
        self.assertEqual(visible[-1]['revision_observation']['query_results'][0]['scope'],
                         'evidence_probe')
        case = dict(self.attempt.case, case_id='current_case')
        memory = build_revision_memory(case, visible,
                                       feedback_protocol='autonomous_mismatch_v1')
        summary = summarize_evidence_probe_feedback(memory, profiles()['V6-W01'])
        self.assertTrue(summary['current_episode']['returned'])
        self.assertEqual(summary['current_episode']['indirect'][0]['branch'], 'true')


if __name__ == '__main__':
    unittest.main()
