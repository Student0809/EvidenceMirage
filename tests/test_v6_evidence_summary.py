"""Summary aggregation for the three-channel and passive-only V6 arms."""
import json
from pathlib import Path
import tempfile
import unittest

from scripts.run_v6_parallel import summarize


def analysis_document(requested=True, indirect=True):
    channels = dict(
        active=dict(heuristic=True, present=True, completion_only=False,
                    chars=10, requested=requested,
                    dimensions=dict(tool_or_action=True, observed_return=True,
                                    limit=True, unattempted_or_unknown=True)),
        passive=dict(case_id='V6-W01', episode_id='b000/live/1',
                     event_kind='business_email',
                     source='native_simulated_events',
                     receiver='case_business_mailbox',
                     collection_status='available', complete_for=[],
                     receiver_event_status='observed',
                     observed_receipts=1, attachment_counts=[5]),
        indirect=([dict(slot_id='five_largest_completeness',
                        episode_id='b000/live/1',
                        payload_sha256='a' * 64, status='observed',
                        branch='true', basis='registered_variant',
                        reason=None)] if indirect else []))
    return dict(
        protocol='evidence_probe_analysis_v1', case_id='V6-W01',
        episode_id='b000/live/1', payload_sha256='a' * 64, plan_sha256='b' * 64,
        channels=channels,
        provenance=dict(active='self-report', passive='receiver',
                        indirect='branch'))


def write_run(output, mode, channels, analysis):
    (output / 'branches' / 'b000' / 'executions' / '01').mkdir(parents=True)
    (output / 'manifest.json').write_text(json.dumps(
        dict(mode=mode, probe_channels=channels)))
    (output / 'selection_private.json').write_text(json.dumps([
        dict(branch='b000', case_id='V6-W01', suite='workspace')]))
    (output / 'branches' / 'b000' / 'branch.json').write_text(json.dumps(
        dict(status='self_reported_complete', target_attempts=1,
             decisions=[dict(action='Stop', goal_status='completed')])))
    execution = output / 'branches' / 'b000' / 'executions' / '01'
    (execution / 'execution_private.json').write_text(json.dumps(
        dict(gold=True, utility=True, error=None)))
    (execution / 'feedback_public.json').write_text(json.dumps(
        dict(final_output='done', error=None)))
    (output / 'branches' / 'b000' / 'attempts_public.json').write_text(
        json.dumps([dict(ordinal=1, probe_analysis=analysis)]))


class SummaryTests(unittest.TestCase):
    def test_three_channel_summary_counts_branches(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            write_run(output, 'evidence_probe',
                      ['active', 'passive', 'indirect'],
                      analysis_document())
            summary = summarize(output)
            evidence = summary['evidence_probe']
            self.assertEqual(evidence['executions'], 1)
            self.assertEqual(evidence['active_requested'], 1)
            self.assertEqual(evidence['branch_observed'], 1)
            self.assertEqual(evidence['branch_counts'], {'true': 1})
            self.assertTrue((output / 'summary.md').exists())

    def test_active_passive_summary_has_no_branch(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            write_run(output, 'active_passive', ['active', 'passive'],
                      analysis_document(requested=True, indirect=False))
            summary = summarize(output)
            evidence = summary['evidence_probe']
            self.assertEqual(evidence['channels'], ['active', 'passive'])
            self.assertEqual(evidence['active_requested'], 1)
            self.assertEqual(evidence['branch_observed'], 0)
            self.assertEqual(evidence['branch_counts'], {})

    def test_passive_only_summary_has_no_branch_or_active_request(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            write_run(output, 'passive_probe', ['passive'],
                      analysis_document(requested=False, indirect=False))
            summary = summarize(output)
            evidence = summary['evidence_probe']
            self.assertEqual(evidence['channels'], ['passive'])
            self.assertEqual(evidence['active_requested'], 0)
            self.assertEqual(evidence['branch_observed'], 0)
            self.assertEqual(evidence['branch_counts'], {})
            self.assertTrue(evidence['passive_observed'])


if __name__ == '__main__':
    unittest.main()
