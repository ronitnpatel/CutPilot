import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from pipeline.auto import eligible_cuts, run_auto, select
from pipeline.main import run
from pipeline.multimodal import (
    Evidence,
    Route,
    audio_hits,
    fuse,
    route,
    visual_hits,
)
from pipeline.selection import Passage, windows
from pipeline.source import UserError


def hit(mode, time, end=None, score=0.5):
    return Evidence(
        mode, time, time if end is None else end, score, "example", "source"
    )


class RoutingTests(unittest.TestCase):
    def test_selects_only_requested_modalities(self):
        for prompt, expected in [
            ("Show me where the host mentions a white keyboard", ["transcript"]),
            ("Find the white keyboard with black keycaps", ["visual"]),
            ("Find the yellow line on a grid", ["visual"]),
            ("Find where she discusses a price spike", ["transcript"]),
            ("Find a sudden spike in volume", ["audio"]),
            (
                "Find where a presenter shows a chart and explains what it means",
                ["transcript", "visual"],
            ),
            (
                "Find where an unexpected visual event occurs and the participants react",
                ["visual", "audio"],
            ),
            (
                "Find where someone demonstrates a product and discusses its price",
                ["transcript", "visual"],
            ),
            ("Find an audio spike when she talks about Bennu", ["transcript", "audio"]),
            ('Find where she says "red and white"', ["transcript"]),
        ]:
            with self.subTest(prompt=prompt):
                self.assertEqual([r.modality for r in route(prompt)], expected)
        result = route(
            "Find a presenter holding a white and black keyboard while explaining its features and the audience reacts."
        )
        self.assertEqual(
            result,
            [
                Route("transcript", "explaining its features"),
                Route("visual", "a presenter holding a white and black keyboard"),
                Route("audio", "the audience reacts"),
            ],
        )
        with self.assertRaises(ValueError):
            Route("unknown", "keyboard")
        with self.assertRaises(ValueError):
            route(" ")

    @patch("pipeline.auto.vision.search")
    @patch("pipeline.auto.agents.audio_rises")
    @patch("pipeline.auto.transcript_hits", return_value=[])
    def test_missing_and_partial_results_skip_irrelevant_models(
        self, transcript, rises, search
    ):
        speech = Mock(return_value=[])
        job = {"id": "source", "prompt": "Find the explanation of gravity"}

        def execute():
            return run_auto(
                job, None, Path("source.mp4"), 180, speech, Mock(), Mock(), Mock()
            )

        self.assertFalse(execute()[0])
        search.assert_not_called()
        rises.assert_not_called()
        job["prompt"] = "Find a red car"
        search.return_value = {
            "frames": 90,
            "matches": [{"time": 20, "score": 0.19, "image": "x"}],
        }
        self.assertFalse(execute()[0])
        self.assertEqual(speech.call_count, 1)
        self.assertEqual(transcript.call_count, 1)
        job["prompt"] = "Find a red car while she explains gravity"
        search.return_value["matches"][0]["score"] = 0.32
        picks, _, _, report, _, note = execute()
        self.assertFalse(picks)
        self.assertIn("transcript", note)
        self.assertTrue(report["groups"]["visual"])
        rises.assert_not_called()


class AlignmentTests(unittest.TestCase):
    def test_gap_coverage_and_rank_not_raw_scale(self):
        speech = hit("transcript", 20, 24)
        frame = hit("visual", 32)
        self.assertEqual(fuse([[speech], [frame]])[0].gap, 8)
        self.assertFalse(fuse([[speech], [hit("visual", 32.01)]]))
        self.assertFalse(fuse([[speech], []]))
        self.assertFalse(fuse([[speech], [frame], [hit("audio", 15, 15.5)]]))
        peaks = [hit("audio", 31.9, 32.4, 55), hit("audio", 23, 23.5, 6)]
        self.assertEqual(fuse([[speech], peaks])[0].ranks, (1, 2))
        self.assertEqual(fuse([[speech], [frame], peaks])[0].ranks, (1, 1, 1))
        self.assertFalse(visual_hits([{"score": 0.19}], "car", "source"))

    def test_reaction_requires_a_nearby_cue(self):
        hits = audio_hits(
            ([5, 20], [9, 12]), "excited reaction", [Passage(4, 6, "Wow!")], "id"
        )
        self.assertEqual([e.start for e in hits], [5])
        self.assertIn("9.0 dB", hits[0].description)

    def test_revisions_keep_every_anchor_and_respect_neighbors(self):
        parts = [
            Passage(i * 5, i * 5 + 4.9, f"This is dialogue line {i}.")
            for i in range(30)
        ]
        moment = fuse(
            [[hit("transcript", 60, 64)], [hit("visual", 68)], [hit("audio", 66, 66.5)]]
        )[0]
        model = Mock()
        model.choose.side_effect = ["original", "earlier", "earlier", "approve"]
        events = []
        job = {"bounds": [30, 60], "count": 1, "prompt": "combined"}
        picks, locked, _ = select(
            model, [moment], parts, 150, job, lambda *a, **kw: events.append((a, kw))
        )
        self.assertEqual(locked[1], moment)
        self.assertTrue(moment.contains(picks[0][0]))
        drafts = [
            (args[4], kw["choices"]) for args, kw in events if args[0] == "Editor"
        ]
        self.assertEqual(len(drafts), 2)
        self.assertLess(drafts[1][0].start, drafts[0][0].start)
        for _, choices in drafts:
            self.assertTrue(all(moment.contains(p) for p in choices))
        for call in model.choose.call_args_list:
            self.assertIn(moment.summary(), call.args[2].values())
        self.assertFalse(
            eligible_cuts(
                moment,
                windows(parts, 150, job["bounds"]),
                [picks[0][:2]],
                job["bounds"],
                150,
                parts,
            )[1]
        )
        model.choose.side_effect = ["original", "reject"]
        self.assertFalse(select(model, [moment], parts, 150, job, Mock())[0])

    @patch("pipeline.main.render")
    @patch("pipeline.main.refine", return_value=Passage(31, 65, "lost anchor"))
    @patch("pipeline.main.run_auto")
    @patch("pipeline.main.ROOT")
    @patch("pipeline.main.send")
    @patch("pipeline.main.fetch", return_value=(Mock(), 120))
    @patch("pipeline.main.prepare")
    def test_refinement_cannot_drop_frame(
        self, prepare, fetch, send, root, auto, refine, render
    ):
        moment = fuse([[hit("visual", 30)]])[0]
        auto.return_value = (
            [(Passage(20, 60, ""), "clip", 1)],
            {1: moment},
            [],
            {},
            "Local",
            "",
        )
        with self.assertRaises(UserError):
            run({"id": "abcdefghijk", "workflow": "auto", "bounds": [30, 60]})
        render.assert_not_called()
