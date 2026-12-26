import os
import unittest
from unittest.mock import patch

from pipeline.render import captions, cues, refine, stamp
from pipeline.selection import Passage, clean, local, sentences, validate_picks, windows
from pipeline.source import UserError, check_length


class PipelineTest(unittest.TestCase):
    def setUp(self):
        self.parts = [
            Passage(n * 10, n * 10 + 9.9, f"The speaker explains idea {n}.")
            for n in range(12)
        ]
        self.options = windows(self.parts, 120, (30, 60))

    def test_source_limit(self):
        for duration in [None, 0, 29, 3601]:
            with self.assertRaises(UserError):
                check_length(duration)
        check_length(1800)
        check_length(3600)

    def test_sentence_grouping(self):
        words = clean(
            [
                [0, 0.3, "Run"],
                [0.31, 0.5, "run"],
                [0.5, 0.8, "fast."],
                [1, 1.3, "Another"],
                [1.3, 2, "sentence!"],
                [8, 9, "outside"],
            ],
            2,
        )
        self.assertEqual(
            [p.text for p in sentences(words)], ["Run fast.", "Another sentence!"]
        )

    def test_windows_do_not_cross_silence(self):
        parts = self.parts[:2] + self.parts[4:6]
        self.assertFalse(windows(parts, 60, (30, 60)))
        for p in self.options.values():
            self.assertTrue(0 <= p.start < p.end <= 120)
            self.assertTrue(30 <= p.end - p.start <= 60)

    def test_llm_intervals(self):
        clips = [
            {"first": a, "last": b, "title": "Story"}
            for a, b in [
                (-1, 4),
                (4, 1),
                (0, 11),
                (4, 4),
                ("1", 4),
                (False, 4),
                (0, 3),
                (0, 3),
                (1, 4),
                (5, 8),
            ]
        ]
        valid = validate_picks({"clips": clips}, self.options, 3)
        self.assertEqual(len(valid), 2)
        self.assertLessEqual(valid[0][0].end, valid[1][0].start)
        self.assertEqual(len(validate_picks({"clips": clips}, self.options, 1)), 1)
        for invalid in [
            [],
            {},
            {"clips": "bad"},
            {"clips": [{"first": 0, "last": 99}]},
        ]:
            with self.assertRaises((ValueError, TypeError)):
                validate_picks(invalid, self.options, 1)

    def test_subtitles_are_relative(self):
        words = [
            (0, 5, "outside"),
            (10, 11, "Hello"),
            (11, 12, "there."),
            (39, 41, "ending."),
            (44, 45, "after"),
        ]
        clip = Passage(10, 40, "")
        self.assertEqual(
            list(cues(words, clip)), [(0, 2, "Hello there."), (29, 30, "ending.")]
        )
        subtitle = captions(words, clip)
        self.assertIn("0:00:00.00,0:00:02.38", subtitle)
        self.assertIn("0:00:29.00,0:00:30.00", subtitle)
        self.assertNotIn("outside", subtitle)
        self.assertEqual(stamp(59.999), "0:01:00.00")

    @patch("pipeline.render.pause_edge", side_effect=[60.4, 0.1, 60.4, 0.1])
    def test_pause_refinement_respects_duration_and_neighbors(self, _):
        p = Passage(0.4, 60, "")
        neighbors = [Passage(60.2, 100, "")]
        adjusted = refine(None, None, p, neighbors, 100, 60)
        self.assertEqual(adjusted.end, 60.2)
        self.assertEqual(adjusted.start, 0.2)
        self.assertEqual(refine(None, None, p, [], 60.1, 60).end, 60.1)

    @unittest.skipUnless(
        os.getenv("MODEL_TEST"), "Set MODEL_TEST=1 to run with cached MiniLM"
    )
    def test_queries_change_results(self):
        topics = [
            "Career advice for applicants interviewing for their first job.",
            "Snow and ice blanket mountains during winter storms.",
        ]
        parts = [Passage(i * 10, i * 10 + 9.9, topics[i // 5]) for i in range(10)]
        options = windows(parts, 100, (30, 50))
        early = local(parts, options, "Find the career advice for job seekers", 1)
        late = local(parts, options, "Where do they talk about winter weather?", 1)
        self.assertLess(early[0][0].start, late[0][0].start)
        self.assertEqual(
            local(parts, options, "Find the parts about quantum physics", 1), []
        )


if __name__ == "__main__":
    unittest.main()
