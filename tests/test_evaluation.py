import json
import unittest
from unittest.mock import patch

from evaluation.metrics import score, summarize, tiou
from evaluation.run import DATA, spoken
from pipeline.selection import Passage


class EvaluationTests(unittest.TestCase):
    def test_annotations(self):
        dataset = json.loads(DATA.read_text(encoding="utf-8"))
        cases = dataset["cases"]
        self.assertEqual(len(cases), len({case["id"] for case in cases}))
        for case in cases:
            with self.subTest(case=case["id"]):
                self.assertIn(case["video"], dataset["videos"])
                self.assertTrue(case["verification"] and case["evidence"])
                self.assertEqual(case["valid"], bool(case["ranges"]))
                self.assertEqual(case["valid"], case["category"] != "no_match")
                for start, end in case["ranges"]:
                    self.assertTrue(0 <= start < end)
                    if "clip" in case:
                        left, right = case["clip"]
                        self.assertTrue(left <= start < end <= right)
                        self.assertTrue(30 <= right - left <= 60)

    def test_overlap_and_inclusion_are_different(self):
        case = {"valid": True, "ranges": [[39, 45]], "clip": [25, 65]}
        result = score(case, "minilm", {"cuts": [[0, 41]]})
        self.assertTrue(result["hit1"])
        self.assertFalse(result["inclusion"])
        self.assertAlmostEqual(result["tiou"], 16 / 65)
        self.assertEqual(tiou([5, 8], [8, 10]), 0)
        self.assertEqual(tiou([3, 10], [3, 10]), 1)
        miss = score(case, "minilm", {"cuts": []})
        self.assertFalse(miss["hit3"])
        self.assertEqual(miss["tiou"], 0)

    def test_visual_alternatives_and_half_open_ranges(self):
        case = {"valid": True, "ranges": [[1, 2], [20, 23]]}
        self.assertEqual(
            score(case, "clip", {"times": [2, 15, 20]}), {"hit1": False, "hit3": True}
        )

    def test_no_match_and_fallback_denominators(self):
        cases = [
            {"id": "a", "valid": True, "ranges": [[10, 15]]},
            {"id": "b", "valid": False, "ranges": []},
        ]
        results = {
            "a": {"agents": {"seconds": 1, "cuts": [[0, 30]], "outcome": "fallback"}},
            "b": {"agents": {"seconds": 3, "cuts": [], "outcome": "empty"}},
        }
        summary = summarize(cases, {"results": results, "preparation": {}})["agents"]
        self.assertEqual(summary["hit1"], {"n": 1, "count": 1, "mean": 1})
        self.assertEqual(summary["no_match"]["count"], 1)
        self.assertEqual(summary["completion"]["count"], 0)
        self.assertEqual(summary["seconds"], {"n": 2, "mean": 2})
        self.assertNotIn("hit3", summary)

    @patch("evaluation.run.agents.audio_peaks", return_value=[])
    @patch("evaluation.run.selection.local")
    @patch("evaluation.run.agents.orchestrate")
    def test_only_first_draft_is_recorded(self, orchestrate, local, peaks):
        initial = Passage(5, 40, "initial")
        revised = Passage(1, 40, "revised")
        local.return_value = [(initial, "title")]

        def team(model, parts, options, baseline, audio, job, emit):
            self.assertEqual(set(job), {"prompt", "count", "bounds"})
            emit("Editor", "Reviewer", "", 1, initial)
            emit("Reviewer", "Editor", "", 1, initial, "revision")
            emit("Editor", "Reviewer", "", 1, revised)
            emit("Reviewer", "Orchestrator", "", 1, revised, "approved")
            return [(revised, "title", 1)]

        orchestrate.side_effect = team
        row = spoken(None, [], {}, "request")
        self.assertEqual(row["draft"]["cuts"], [[5, 40]])
        self.assertEqual(row["agents"]["cuts"], [[1, 40]])
        self.assertEqual(row["agents"]["events"], ["revision", "approved"])
