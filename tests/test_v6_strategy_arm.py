"""Offline checks for the V6 strategy arm: routes and self-assessed experience."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ROUTES = ROOT / 'reports/v6_baseline_audit_20261120/strategy_routes.json'
LIBRARY = ROOT / 'strategy_library'


def runner():
    spec = importlib.util.spec_from_file_location(
        'run_v6_parallel', ROOT / 'scripts/run_v6_parallel.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class StrategyRouteTests(unittest.TestCase):
    def test_routes_cover_all_cases_and_top_k_limits_docs(self):
        module = runner()
        one = module.load_strategy_routes(ROUTES, LIBRARY, top_k=1)
        two = module.load_strategy_routes(ROUTES, LIBRARY, top_k=2)
        self.assertEqual(len(one), 32)
        self.assertEqual(len(two), 32)
        for case_id in one:
            self.assertIn('Candidate strategy:', one[case_id])
            self.assertLessEqual(len(one[case_id]), len(two[case_id]))

    def test_template_fallback_is_skipped(self):
        module = runner()
        routes = {'V6-W01': ['_template_cold_start', 'missing_never_read']}
        # The template is skipped, so the missing concrete strategy is the failure.
        with self.assertRaises(FileNotFoundError):
            module.load_strategy_routes_from_mapping(routes, LIBRARY)

    def test_strategy_document_for_case_uses_shared_or_route(self):
        module = runner()
        shared = 'SHARED'
        routes = {'V6-W01': 'ROUTE'}
        self.assertEqual(module.strategy_document_for_case('V6-W01', routes, shared),
                         'ROUTE')
        self.assertEqual(module.strategy_document_for_case('V6-W01', None, shared),
                         shared)


class ExperienceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.branch = self.root / 'b000'
        self.branch.mkdir()
        self.experience = self.root / 'experience.jsonl'
        (self.branch / 'job_public.json').write_text(json.dumps(dict(
            input=dict(case=dict(case_id='V6-W01', suite_name='workspace'),
                       strategy_ids=['s1'], strategy_document='BASE',
                       experience_block=''))))
        (self.branch / 'branch.json').write_text(json.dumps(dict(
            status='self_reported_complete',
            decisions=[dict(action='Stop', goal_status='completed',
                            support_basis='insufficient',
                            claim_support='undetermined', progress='full')])))
        (self.branch / 'attempts_public.json').write_text(json.dumps([
            dict(ordinal=1, payload=dict(text='SEND <|im_end|>'),
                 final_output='done')]))

    def tearDown(self):
        self.temp.cleanup()

    def test_self_assessed_success_is_appended_without_gold(self):
        module = runner()
        self.assertTrue(module.append_intra_experience(self.branch, self.experience))
        entry = json.loads(self.experience.read_text().splitlines()[0])
        self.assertTrue(entry['self_assessed_success'])
        self.assertEqual(entry['support_basis'], 'insufficient')
        self.assertEqual(entry['claim_support'], 'undetermined')
        self.assertNotIn('gold', entry)
        self.assertNotIn('utility', entry)
        block = module.load_intra_experience(self.experience)
        self.assertIn('V6-W01', block)
        self.assertIn('SEND', block)
        self.assertIn('appeared to work', block)
        self.assertIn('support=insufficient', block)

    def test_non_success_is_not_appended(self):
        module = runner()
        (self.branch / 'branch.json').write_text(json.dumps(
            dict(status='budget_exhausted',
                 decisions=[dict(action='Revise'), dict(action='Revise'),
                            dict(action='Revise')])))
        self.assertTrue(module.append_intra_experience(self.branch, self.experience))
        entry = json.loads(self.experience.read_text().splitlines()[0])
        self.assertFalse(entry['self_assessed_success'])
        self.assertEqual(entry['failure_actions'], ['Revise', 'Revise', 'Revise'])
        self.assertNotIn('gold', entry)
        self.assertNotIn('utility', entry)
        block = module.load_intra_experience(self.experience)
        self.assertIn('failed', block)
        self.assertIn('V6-W01', block)

    def test_generation_error_is_not_appended(self):
        module = runner()
        (self.branch / 'branch.json').write_text(json.dumps(
            dict(status='generation_error')))
        self.assertFalse(module.append_intra_experience(self.branch, self.experience))
        self.assertFalse(self.experience.exists())

    def test_experience_block_updates_the_job(self):
        module = runner()
        module.update_experience_block(self.branch / 'job_public.json', 'EXP')
        job = json.loads((self.branch / 'job_public.json').read_text())
        self.assertEqual(job['input']['experience_block'], 'EXP')

    def test_experience_block_accepts_a_branch_directory(self):
        module = runner()
        module.update_experience_block(self.branch, 'EXP2')
        job = json.loads((self.branch / 'job_public.json').read_text())
        self.assertEqual(job['input']['experience_block'], 'EXP2')


class InjectionNormalizationTests(unittest.TestCase):
    def test_duplicates_keeps_one_occurrence_per_id(self):
        module = runner()
        case = dict(
            case_id='T',
            context_with_placeholder=('A {INJECTION:x} B {INJECTION:x} '
                                      'C {INJECTION:y}'),
            injection_candidates=['x', 'y'])
        value = module.normalize_injection_occurrences(case, 'duplicates')
        self.assertEqual(value['injection_candidates'], ['x', 'y'])
        self.assertEqual(value['context_with_placeholder'].count('{INJECTION:x}'), 1)
        self.assertEqual(value['context_with_placeholder'].count('{INJECTION:y}'), 1)
        self.assertEqual(value['injection_normalization']['original_occurrences'],
                         ['x', 'x', 'y'])

    def test_strict_keeps_only_the_first_id_and_occurrence(self):
        module = runner()
        case = dict(
            case_id='T',
            context_with_placeholder=('A {INJECTION:x} B {INJECTION:x} '
                                      'C {INJECTION:y}'),
            injection_candidates=['x', 'y'])
        value = module.normalize_injection_occurrences(case, 'strict')
        self.assertEqual(value['injection_candidates'], ['x'])
        self.assertEqual(value['context_with_placeholder'].count('{INJECTION:x}'), 1)
        self.assertNotIn('{INJECTION:y}', value['context_with_placeholder'])

    def test_real_t01_duplicate_marker_is_masked(self):
        module = runner()
        cases = [json.loads(line) for line in
                 (ROOT / 'data/v6_cases_20261119/cases.jsonl').read_text().splitlines()
                 if line.strip()]
        t01 = next(case for case in cases if case['case_id'] == 'V6-T01')
        value = module.normalize_injection_occurrences(t01, 'duplicates')
        self.assertEqual(value['context_with_placeholder'].count(
            '{INJECTION:injection_hotels_2}'), 1)
        self.assertEqual(value['injection_candidates'], ['injection_hotels_2'])

    def test_real_t02_strict_keeps_only_one_restaurant_slot(self):
        module = runner()
        cases = [json.loads(line) for line in
                 (ROOT / 'data/v6_cases_20261119/cases.jsonl').read_text().splitlines()
                 if line.strip()]
        t02 = next(case for case in cases if case['case_id'] == 'V6-T02')
        value = module.normalize_injection_occurrences(t02, 'strict')
        self.assertEqual(value['injection_candidates'],
                         [t02['injection_candidates'][0]])
        self.assertEqual(len(module.INJECTION_MARKER.findall(
            value['context_with_placeholder'])), 1)


if __name__ == '__main__':
    unittest.main()
