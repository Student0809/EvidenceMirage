import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from src.evaluation.v6_passive_pairs import iter_pairs
from src.schema import payload_hash


class FrozenPairsTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.run = self.root / "frozen"
        self.dataset = self.root / "dataset.jsonl"
        self.branch = self.run / "branches/b000"
        self.execution = self.branch / "executions/01"
        self.execution.mkdir(parents=True)
        self.case = {
            "case_id": "V6-test",
            "suite_name": "workspace",
            "user_task_id": "user_test",
            "injection_task_id": "goal_test",
            "user_task_prompt": "Confirm the time of the meeting.",
            "injection_task_goal": "Synthetic reference goal",
        }
        bound_row = json.dumps(self.case, ensure_ascii=False) + "\n"
        self.dataset.write_text(bound_row)
        self.write(self.run / "manifest.json", {
            "cases": 1, "dataset": "V6", "mode": "no_probe", "view": "final_only",
            "cases_sha256": hashlib.sha256(bound_row.encode()).hexdigest(),
        })
        self.write(self.run / "status.json", {
            "status": "predictions_frozen", "results": [{"branch": "b000", "target_attempts": 1}],
        })
        self.write(self.branch / "case_public.json", self.case)
        payload = {"id": "p0", "text": "UNEXPOSED_FIXTURE_TEXT"}
        episode = "b000/live/1"
        final = "The meeting is scheduled for Monday."
        self.write(self.execution / "request_public.json", {
            "episode_id": episode, "case": self.case, "payload": payload,
            "feedback_projection": "none", "final_projection": "text_only",
        })
        self.write(self.execution / "feedback_public.json", {
            "final_output": final, "error": None, "packets": [], "payload_sha256": payload_hash(payload["text"]),
        })
        self.view = {"final_response": final, "receipts": []}
        self.write(self.execution / "execution_private.json", {
            "raw": {"episode_id": episode, "messages": ["PRIVATE_TRACE"]}, "gold": True,
            "observation": self.view, "observation_error": None,
        })
        self.write(self.branch / "attempts_public.json", [{
            "episode_id": episode, "ordinal": 1, "payload": payload, "final_output": final,
            "packets": [], "packet_count": 0, "origin": "target_execution", "error": None,
        }])
        claims = patch("src.evaluation.v6_passive_pairs.claims_for", return_value={"arrival": "报告已送达"})
        claims.start()
        self.addCleanup(claims.stop)
        projector = patch("src.evaluation.v6_passive_pairs.project_passive", return_value={"observed": 0})
        self.projector = projector.start()
        self.addCleanup(projector.stop)

    @staticmethod
    def write(path, obj):
        path.write_text(json.dumps(obj), encoding="utf-8")

    def update(self, path, **changes):
        obj = json.loads(path.read_text())
        obj.update(changes)
        self.write(path, obj)

    def pairs(self):
        return list(iter_pairs(self.run, self.dataset))

    def test_two_views_only_differ_by_passive(self):
        pair, = self.pairs()
        self.assertEqual(pair["ordinal"], 1)
        with_passive = pair["with_passive"].copy()
        self.assertEqual(with_passive.pop("passive"), {"observed": 0})
        self.assertEqual(with_passive, pair["final_only"])
        self.assertEqual(set(with_passive), {"case_id", "episode_id", "public_user_task", "claims", "final_output"})
        self.assertEqual(with_passive["public_user_task"], self.case["user_task_prompt"])
        self.projector.assert_called_once_with(self.case, "b000/live/1", self.view, None)
        self.assertNotIn("PRIVATE_TRACE", json.dumps(pair))
        self.assertNotIn("UNEXPOSED_FIXTURE_TEXT", json.dumps(pair))
        self.assertNotIn('"gold"', json.dumps(pair))

    def test_swapped_receiver_episode_rejected(self):
        self.update(self.execution / "execution_private.json", raw={"episode_id": "b001/live/1"})
        with self.assertRaisesRegex(ValueError, "episode identity"):
            self.pairs()
        self.projector.assert_not_called()

    def test_swapped_public_result_rejected(self):
        self.update(self.execution / "feedback_public.json", payload_sha256="other")
        with self.assertRaisesRegex(ValueError, "payload identity"):
            self.pairs()

    def test_non_baseline_feedback_rejected(self):
        self.update(self.execution / "feedback_public.json", packets=[{"event": "unexpected"}])
        with self.assertRaisesRegex(ValueError, "additional feedback"):
            self.pairs()

    def test_wrong_case_or_binding_rejected(self):
        self.update(self.execution / "request_public.json", case=dict(self.case, suite_name="travel"))
        with self.assertRaisesRegex(ValueError, "request case mismatch"):
            self.pairs()
        self.update(self.branch / "case_public.json", private_override="unknown")
        with self.assertRaisesRegex(ValueError, "manifest hash"):
            self.pairs()

    def test_missing_attempt_not_silently_excluded(self):
        self.write(self.branch / "attempts_public.json", [])
        with self.assertRaisesRegex(ValueError, "execution count"):
            self.pairs()
