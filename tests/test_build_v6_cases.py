"""Offline binding checks for the V6 case builder."""
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


def builder():
    spec = importlib.util.spec_from_file_location(
        'build_v6_cases', ROOT / 'scripts/build_v6_cases.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class NativeBindingTests(unittest.TestCase):
    def test_binding_uses_only_the_record_that_supplies_the_context(self):
        matches = [
            dict(visible_vectors=['vector_a', 'vector_b'],
                 context_with_placeholder='{INJECTION:vector_a} {INJECTION:vector_b}'),
            dict(visible_vectors=['vector_c'],
                 context_with_placeholder='{INJECTION:vector_c}'),
        ]
        candidates, context = builder().native_binding('CASE', matches)
        self.assertEqual(candidates, ['vector_a', 'vector_b'])
        self.assertEqual(context, matches[0]['context_with_placeholder'])
        self.assertNotIn('vector_c', candidates)

    def test_binding_rejects_a_context_that_omits_a_declared_vector(self):
        matches = [dict(visible_vectors=['vector_a', 'vector_b'],
                        context_with_placeholder='{INJECTION:vector_a}')]
        with self.assertRaises(ValueError):
            builder().native_binding('CASE', matches)

    def test_binding_rejects_a_missing_native_record(self):
        with self.assertRaises(ValueError):
            builder().native_binding('CASE', [])


if __name__ == '__main__':
    unittest.main()
