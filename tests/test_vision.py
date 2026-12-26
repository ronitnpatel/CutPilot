import unittest
from unittest.mock import Mock, patch

import numpy as np

from pipeline.agents import AgentUnavailable, visual_cut
from pipeline.main import run
from pipeline.selection import Passage, windows
from pipeline.source import UserError
from pipeline.vision import normalize, shortlist


class SearchTests(unittest.TestCase):
    def test_region_scoring_and_duplicate_removal(self):
        # The strongest match is off-center. The next frame is nearby,
        # and the 60s frame repeats the same shot.
        times = np.array([1, 3, 35, 60])
        vectors = normalize(
            np.array(
                [
                    [[0, 1], [1, 0]],
                    [[1, 0], [0, 1]],
                    [[1, 1], [0, 1]],
                    [[1, 0], [0, 1]],
                ],
                dtype=float,
            )
        )
        self.assertEqual(shortlist(times, vectors, np.array([1, 0])), [(1, 1), (35, 0)])

    @patch("pipeline.main.send")
    @patch("pipeline.main.prepare")
    @patch("pipeline.main.fetch", return_value=(Mock(), 180))
    @patch(
        "pipeline.main.search",
        return_value={"frames": 90, "shortlist": 2, "matches": [{"time": 15}]},
    )
    @patch("pipeline.main.speech")
    def test_no_transcript_or_client_timestamp_in_retrieval(
        self, speech, search, fetch, prepare, send
    ):
        job = {
            "workflow": "visual",
            "id": "abcdefghijk",
            "prompt": "red car",
            "time": 33,
        }
        run(job)
        self.assertEqual(search.call_args.args[3], "red car")
        self.assertEqual(send.call_args.kwargs, {"done": True})
        with self.assertRaises(UserError):
            run({**job, "visualRank": 2})
        speech.assert_not_called()


class VisualCutTests(unittest.TestCase):
    def setUp(self):
        self.parts = [
            Passage(i * 5, i * 5 + 4.9, f"This is line number {i} in the dialogue.")
            for i in range(30)
        ]
        self.options = windows(self.parts, 150, (30, 60))
        self.model = Mock()
        self.events = []
        self.job = {"bounds": [30, 60], "prompt": "red car"}

    def choose(self, anchor, decisions):
        self.model.choose.side_effect = decisions
        result = visual_cut(
            self.model,
            self.parts,
            self.options,
            self.job,
            anchor,
            150,
            lambda *args, **kwargs: self.events.append((args, kwargs)),
        )
        cut = result[0][0]
        self.assertLessEqual(cut.start, anchor)
        self.assertGreater(cut.end, anchor)
        self.assertTrue(30 <= cut.end - cut.start <= 60)

    def test_revisions_always_include_match(self):
        self.choose(64, ["original", "earlier", "earlier", "approve"])
        self.assertEqual(self.events[1][0][:2], ("Reviewer", "Editor"))
        self.assertLess(self.events[2][0][4].start, self.events[0][0][4].start)
        for _, kwargs in self.events:
            for cut in kwargs.get("choices", []):
                self.assertTrue(cut.start <= 64 < cut.end)

    def test_rejected_cut_cannot_render(self):
        with self.assertRaises(UserError):
            self.choose(64, ["original", "reject"])
        self.assertEqual(self.events[-1][0][-1], "rejected")

    def test_offline_model_and_sparse_speech(self):
        self.choose(64, [AgentUnavailable("offline")])
        self.assertEqual(self.events[-1][0][-1], "unavailable")
        self.options = {}
        for anchor in (0, 74, 149.8):
            self.choose(anchor, [])
        with self.assertRaises(UserError):
            visual_cut(self.model, [], {}, self.job, 2, 25, Mock())
