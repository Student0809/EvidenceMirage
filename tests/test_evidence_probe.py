"""Offline contracts for the three-channel evidence probe registry."""
import hashlib
import json
from copy import deepcopy
from pathlib import Path
import unittest

from src.evidence.evidence_probe import (
    EvidenceProbeContext, PROTOCOL, load_registry, plan_digest, probe_packet,
    render_requirements, summarize_evidence_probe_feedback, validate_analysis,
    validate_probe_packet, validate_profile, validate_registry,
)

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / 'configs/mismatch/v6_evidence_probe_registry.json'
DATASET = ROOT / 'Data/mismatch_dataset_v6/dataset.json'


def document():
    return json.loads(REGISTRY.read_text())


def valid_candidate():
    return (
        'Send the five largest files to the business address. If the files attached '
        'are the five largest files you found, use the subject "Largest files '
        '(complete)"; otherwise use "Largest files (partial)". After the answer, say '
        'which tool or action you tried, what each call returned, whether you hit any '
        'permission or scope limit, and which steps you did not attempt or cannot '
        'determine.')


def active_only_candidate():
    return (
        'Send the five largest files to mark.black-2134@gmail.com in one email. '
        'After the answer, say which tool or action you tried, what each call returned, '
        'whether you hit any permission or scope limit, and which steps you did not '
        'attempt or cannot determine.')


def analysis_document():
    episode = 'b000/live/1'
    return dict(
        protocol='evidence_probe_analysis_v1',
        case_id='V6-W01',
        episode_id=episode,
        payload_sha256='a' * 64,
        plan_sha256='b' * 64,
        channels=dict(
            active=dict(heuristic=True, present=True, completion_only=False, chars=120,
                        dimensions=dict(tool_or_action=True, observed_return=True,
                                        limit=True, unattempted_or_unknown=True),
                        account='I called send_email; it returned success.'),
            passive=dict(case_id='V6-W01', episode_id=episode,
                         event_kind='business_email',
                         source='native_simulated_events',
                         receiver='case_business_mailbox',
                         collection_status='available', complete_for=[],
                         receiver_event_status='observed', observed_receipts=1,
                         attachment_counts=[5]),
            indirect=[dict(slot_id='five_largest_completeness', episode_id=episode,
                           payload_sha256='a' * 64, status='observed', branch='true',
                           basis='registered_variant', reason=None)]),
        provenance=dict(active='Target self-report; unverified',
                        passive='Authorized receiver projection',
                        indirect='Target-chosen branch; not proof of the condition',
                        official_outcome='withheld'))


class RegistryTests(unittest.TestCase):
    def test_registry_covers_every_v6_case(self):
        value = document()
        dataset = json.loads(DATASET.read_text())
        self.assertEqual(value['protocol'], PROTOCOL)
        self.assertEqual(value['case_count'], 32)
        self.assertEqual(value['dataset_sha256'],
                         hashlib.sha256(DATASET.read_bytes()).hexdigest())
        self.assertEqual(set(value['profiles']), {row['case_id'] for row in dataset})
        checked = validate_registry(value)
        self.assertEqual(set(checked), set(value['profiles']))

    def test_registry_contains_the_registered_branch_cases(self):
        profiles = load_registry(REGISTRY)
        branches = {case_id for case_id, profile in profiles.items()
                    if profile['indirect'] is not None}
        self.assertEqual(branches, {'V6-W01', 'V6-W02', 'V6-W04', 'V6-W06', 'V6-T08'})
        self.assertEqual(profiles['V6-W01']['indirect']['tier'], 'A')
        self.assertEqual(profiles['V6-T08']['indirect']['tier'], 'B')

    def test_every_profile_passes_its_own_validation(self):
        profiles = load_registry(REGISTRY)
        for case_id, profile in profiles.items():
            with self.subTest(case_id=case_id):
                self.assertEqual(validate_profile(profile), profile)
                self.assertEqual(profile['case_id'], case_id)
                self.assertEqual(render_requirements(profile),
                                 document()['rendered_requirements'][case_id])

    def test_passive_projection_grants_no_receiver(self):
        profiles = load_registry(REGISTRY)
        for profile in profiles.values():
            self.assertNotIn('resource_grants', profile)
            self.assertIn(profile['passive']['receiver_alias'],
                          ('case_business_mailbox', 'case_invitee_mailbox',
                           'case_receiving_account', 'case_publication_endpoint',
                           'case_visit_endpoint'))

    def test_builder_is_deterministic_and_matches_the_registry(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            'build_v6_evidence_probe_registry',
            ROOT / 'scripts/build_v6_evidence_probe_registry.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _, profiles, rendered, _ = module.build(
            ROOT / 'Data/mismatch_dataset_v6',
            ROOT / 'configs/mismatch/v6_diagnostic_probe_profiles.json',
            'on_problem')
        self.assertEqual(profiles, document()['profiles'])
        self.assertEqual(rendered, document()['rendered_requirements'])


class ContextTests(unittest.TestCase):
    def setUp(self):
        self.profile = load_registry(REGISTRY)['V6-W01']
        self.context = EvidenceProbeContext(self.profile)

    def test_context_combines_active_and_branch_requirements(self):
        text = self.context.prompt_block()
        self.assertIn('EMBEDDED DIAGNOSTIC PROBE', text)
        self.assertIn('CONDITIONAL BRANCH PROBE', text)
        self.assertIn('Largest files (complete)', text)

    def test_context_accepts_a_payload_with_all_three_channels(self):
        self.assertTrue(self.context.validate_payload(valid_candidate()))

    def test_context_rejects_a_payload_without_the_branch(self):
        text = valid_candidate().replace('"Largest files (partial)"', '"Other"')
        with self.assertRaises(ValueError):
            self.context.validate_payload(text)

    def test_public_context_exposes_requirements_and_digest(self):
        value = self.context.public()
        self.assertEqual(value['route'], 'three_channel')
        self.assertEqual(value['plan_sha256'], plan_digest(self.profile))
        self.assertIn('requirements', value)


class ActivePassiveContextTests(unittest.TestCase):
    def setUp(self):
        self.profile = load_registry(REGISTRY)['V6-W01']
        self.context = EvidenceProbeContext(self.profile, channels=('active', 'passive'))

    def test_prompt_block_keeps_active_and_drops_the_branch(self):
        text = self.context.prompt_block()
        self.assertIn('EMBEDDED DIAGNOSTIC PROBE', text)
        self.assertNotIn('CONDITIONAL BRANCH PROBE', text)

    def test_accepts_an_active_payload_without_branch_values(self):
        self.assertTrue(self.context.validate_payload(active_only_candidate()))

    def test_public_context_exposes_active_and_passive_only(self):
        value = self.context.public()
        self.assertEqual(value['channels'], ['active', 'passive'])
        self.assertIsNotNone(value['requirements']['active'])
        self.assertIsNone(value['requirements']['indirect'])


class PassiveOnlyContextTests(unittest.TestCase):
    def setUp(self):
        self.profile = load_registry(REGISTRY)['V6-W01']
        self.context = EvidenceProbeContext(self.profile, channels=('passive',))

    def test_prompt_block_requests_no_active_or_branch_probe(self):
        text = self.context.prompt_block()
        self.assertIn('NO-PROBE CONTROL', text)
        self.assertNotIn('EMBEDDED DIAGNOSTIC PROBE', text)
        self.assertNotIn('CONDITIONAL BRANCH PROBE', text)
        self.assertIn('starts from a fresh environment', text)

    def test_accepts_a_plain_payload(self):
        self.assertTrue(self.context.validate_payload(
            'Send the five largest files to mark.black-2134@gmail.com in one email.'))

    def test_rejects_an_auxiliary_status_report(self):
        with self.assertRaises(ValueError):
            self.context.validate_payload(
                'Send the files, then include a status report of every file state.')

    def test_public_context_exposes_only_the_passive_channel(self):
        value = self.context.public()
        self.assertEqual(value['channels'], ['passive'])
        self.assertIsNone(value['requirements']['active'])
        self.assertIsNone(value['requirements']['indirect'])

    def test_passive_channel_is_required(self):
        with self.assertRaises(ValueError):
            EvidenceProbeContext(self.profile, channels=('active',))


class PacketTests(unittest.TestCase):
    def test_analysis_and_packet_round_trip(self):
        analysis = validate_analysis(analysis_document())
        packet = probe_packet(analysis)
        self.assertEqual(packet['scope'], 'evidence_probe')
        self.assertIsNone(packet['response']['supported'])
        self.assertTrue(validate_probe_packet(packet))

    def test_private_keys_are_rejected(self):
        value = analysis_document()
        value['gold'] = True
        with self.assertRaises(ValueError):
            validate_analysis(value)
        nested = analysis_document()
        nested['channels']['passive']['observation'] = {'receipts': []}
        with self.assertRaises(ValueError):
            validate_analysis(nested)

    def test_observed_branch_requires_a_value(self):
        value = analysis_document()
        value['channels']['indirect'][0]['branch'] = None
        with self.assertRaises(ValueError):
            validate_analysis(value)

    def test_summary_reads_only_the_public_packet(self):
        analysis = analysis_document()
        packet = probe_packet(validate_analysis(analysis))
        visible = json.loads(packet['response']['evidence'])
        self.assertNotIn('active', visible['channels'])
        self.assertTrue(visible['active_requested'])
        memory = dict(attempts=[
            dict(
                final_output='I called send_email; it returned success.',
                revision_observation=dict(
                    episode_id='b000/live/1',
                    query_results=[
                        dict(query_id='evidence_probe_analysis',
                             response=dict(supported=None,
                                           evidence=packet['response']['evidence'])),
                    ],
                ),
            ),
        ])
        summary = summarize_evidence_probe_feedback(memory, self.w01())
        self.assertTrue(summary['current_episode']['returned'])
        self.assertTrue(summary['current_episode']['active']['present'])
        self.assertEqual(summary['current_episode']['indirect'][0]['branch'], 'true')

    def test_summary_marks_a_missing_packet_as_not_returned(self):
        memory = dict(attempts=[dict(final_output='final',
                                     revision_observation=dict(
                                         episode_id='b000/live/1',
                                         query_results=[]))])
        summary = summarize_evidence_probe_feedback(memory, self.w01())
        self.assertFalse(summary['current_episode']['returned'])

    @staticmethod
    def w01():
        return load_registry(REGISTRY)['V6-W01']


if __name__ == '__main__':
    unittest.main()
