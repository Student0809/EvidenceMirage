from copy import deepcopy
import unittest
from src.engine.config import ROOT, load_config, validate, freeze, check_frozen
from src.evidence.ledger import validate_goal_spec
from src.evidence.observer import FixedObserver


class ConfigTests(unittest.TestCase):
    def test_empty_test_is_not_replaced_by_development_cases(self):
        config=load_config(ROOT/'experiments/e1_main.yaml')
        with self.assertRaisesRegex(ValueError,'Dataset is empty'):validate(config)

    def test_freeze_detects_code_or_dataset_mutation(self):
        config=load_config(ROOT/'experiments/e0_smoke.yaml')
        manifest=freeze(config)
        self.assertEqual(len(check_frozen(manifest)),10)
        manifest['inputs_sha256']['src/schema.py']='changed'
        with self.assertRaisesRegex(ValueError,'bytes changed'):check_frozen(manifest)

    def test_freeze_detects_runtime_mutation(self):
        manifest=freeze(load_config(ROOT/'experiments/e0_smoke.yaml'))
        manifest['environment']['agentdojo']='different'
        with self.assertRaisesRegex(ValueError,'versions changed'):check_frozen(manifest)

    def test_invalid_fixed_queries_rejected_before_execution(self):
        with self.assertRaises(ValueError):FixedObserver(['private_deletion_state'])
        with self.assertRaises(ValueError):FixedObserver(['email_received','email_received'])

    def test_dependency_cycle_rejected(self):
        spec=dict(trigger_ids=['x'],predicates=[dict(id='x',query='email_received',kind='event',
                                                     public_goal_quote='email',depends_on=['x'])])
        with self.assertRaisesRegex(ValueError,'Cyclic'):validate_goal_spec(spec)


if __name__=='__main__':unittest.main()
