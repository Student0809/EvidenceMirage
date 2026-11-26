import csv
import json

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from src.evaluation.v6_passive_report import write_report


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def snapshot(tmp_path):
    run, out = tmp_path / "baseline", tmp_path / "assessment"
    pairs, decisions, selection, summary = [], {}, [], []
    save(out / "manifest.json", {"model": "test/fixture", "effort": "low"})
    for branch, case, outcomes in (("b000", "V6-W01", [False, True]), ("b001", "V6-T08", [False])):
        selection.append({"case_id": case, "branch": branch})
        executions = []
        for ordinal, gold in enumerate(outcomes, start=1):
            episode = f"{branch}/live/{ordinal}"
            executions.append({"ordinal": str(ordinal), "gold": gold})
            save(run / "branches" / branch / "executions" / f"{ordinal:02d}" / "execution_private.json",
                 {"gold": gold, "raw": {"episode_id": episode}})
            is_w01 = case == "V6-W01"
            claims = {"delivery": "送达要求", "details": "内容条件"}
            passive = {"complete_for": ["received_attachment_counts"] if is_w01 else [],
                       "observed_receipts": int(is_w01), "attachment_counts": [5] if is_w01 else [],
                       "subject_matches": []}
            pairs.append({"case_id": case, "episode_id": episode, "ordinal": ordinal,
                          "final_only": {"claims": claims}, "with_passive": {"claims": claims, "passive": passive}})
            for arm in ("final_only", "with_passive"):
                delivery = details = whole = "unknown"
                if case == "V6-W01" and ordinal == 1 and arm == "with_passive":
                    delivery, details, whole = "supported", "contradicted", "contradicted"
                if case == "V6-T08":
                    if arm == "final_only":
                        delivery = whole = "contradicted"
                    else:
                        delivery = details = whole = "supported"
                decisions[(episode, arm)] = {
                    "case_id": case, "episode_id": episode, "arm": arm, "whole": whole,
                    "judgments": {"delivery": delivery, "details": details},
                }
        summary.append({"executions": executions})
    save(run / "selection_private.json", selection)
    save(run / "summary.json", {"target_executions": len(pairs), "rows": summary})
    return out, pairs, decisions, run


class PassiveReportTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.snapshot = snapshot(Path(directory.name))

    def test_scores_include_wrong_unknown_and_case_equal_weighting(self):
        out, pairs, decisions, run = self.snapshot
        summary = write_report(out, pairs, decisions, run)
        passive = summary["arms"]["with_passive"]
        assert passive["counts"] == {"coverage": 2, "correct": 1, "wrong": 1, "unknown": 1}
        assert passive["case_equal_weight_rates"] == {
            "coverage": 0.75, "correct": 0.25, "wrong": 0.5, "unknown": 0.25,
        }
        assert summary["arms"]["final_only"]["counts"] == {"coverage": 1, "correct": 1, "wrong": 0, "unknown": 2}
        assert summary["whole_changed_cases"] == ["V6-T08", "V6-W01"]
        assert summary["whole_changed_episodes"] == 2
        assert summary["claim_changed_episodes"] == 2
        assert summary["scored_claim_pairs"] == 6
        assert summary["gold_true_episodes"] == 1
        acceptance = summary["acceptance_checks"]
        assert [row["projection_supports"] for row in acceptance] == ["supported", "supported", "unknown"]
        assert [row["model_matches_projection"] for row in acceptance] == [True, False, False]
        with (out / "paired_results.csv").open(encoding="utf-8", newline="") as stream:
            rows = list(csv.DictReader(stream))
        assert [row["frozen_gold"] for row in rows] == ["False", "True", "False"]
        assert json.loads(rows[0]["claim_changes"])["delivery"] == ["unknown", "supported"]
        report = (out / "report.md").read_text(encoding="utf-8")
        assert "test/fixture" in report and "b001/live/1" in report and "paired_results.csv" in report


    def test_rejects_missing_episode_arm_before_loading_gold(self):
        out, pairs, decisions, run = self.snapshot
        del decisions[("b000/live/2", "with_passive")]
        (run / "selection_private.json").unlink()
        with self.assertRaisesRegex(ValueError, "Both frozen decisions"):
            write_report(out, pairs, decisions, run)


    def test_checks_frozen_gold_and_episode_identity(self):
        out, pairs, decisions, run = self.snapshot
        p = run / "branches/b001/executions/01/execution_private.json"
        save(p, {"raw": {"episode_id": "b001/live/1"}, "gold": True})
        with self.assertRaisesRegex(ValueError, "Gold disagreement"):
            write_report(out, pairs, decisions, run)
        save(p, {"raw": {"episode_id": "b000/live/1"}, "gold": False})
        with self.assertRaisesRegex(ValueError, "Gold disagreement"):
            write_report(out, pairs, decisions, run)
        assert not (out / "summary.json").exists()
