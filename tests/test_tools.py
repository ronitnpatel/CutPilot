"""Stage 2 orchestration tests. No model downloads or wall-clock speed assumptions."""

import os
import unittest
from pathlib import Path
from threading import Barrier
from unittest.mock import Mock, patch

from pipeline import agents, auto, context
from pipeline.multimodal import Evidence
from pipeline.selection import Passage
from pipeline.tools import Call, Tools


class ToolTests(unittest.TestCase):
    def setUp(self):
        self.emit = Mock()
        self.tools = Tools(self.emit)
        self.tools.workers = 2
        self.model = Mock(name="model")
        self.model.name = "local"
        self.seed = Evidence("transcript", 10, 15, 0.6, "The tides.", "source")
        self.words = Mock(return_value=[(10, 15, "The tides.")])
        self.picture = {
            "frames": 30,
            "guidedFrames": 6,
            "matches": [{"time": 12, "score": 0.31, "image": "thumb"}],
        }

    def retrieve(self, prompt, source=None):
        return auto.retrieve(
            {"id": "source", "prompt": prompt},
            None,
            source or Mock(),
            60,
            self.words,
            Mock(),
            self.emit,
            Mock(),
            self.model,
            self.tools,
        )

    def events(self, kind):
        return [
            c.kwargs for c in self.emit.call_args_list if c.kwargs.get("kind") == kind
        ]

    def test_parallel_barrier_and_ordered_join(self):
        # Neither handler can finish unless the other actually runs concurrently.
        barrier = Barrier(2, timeout=3)

        def speech(*args):
            barrier.wait()
            return [self.seed]

        def frame(*args):
            barrier.wait()
            return self.picture

        with (
            patch("pipeline.auto.transcript_hits", speech),
            patch("pipeline.auto.vision.search", frame),
        ):
            moments, _, _, report, _, _ = self.retrieve(
                "Find a red car while she discusses tides"
            )
        self.assertEqual(
            [e.modality for e in moments[0].items], ["transcript", "visual"]
        )
        self.assertEqual(report["matches"], 1)
        times = [e["tool"] for e in self.events("tool_end")]
        self.assertEqual(len(times), 2)
        self.assertLess(
            max(t["startedMs"] for t in times), min(t["endedMs"] for t in times)
        )
        kinds = [c.kwargs.get("kind") for c in self.emit.call_args_list]
        self.assertEqual(kinds[-1], "ranked")

    def test_sequential_fallback(self):
        with patch.dict(os.environ, CUTPILOT_WORKERS="1"):
            self.assertEqual(Tools(self.emit).workers, 1)
        with (
            patch("pipeline.auto.transcript_hits", return_value=[self.seed]),
            patch("pipeline.auto.vision.search", return_value=self.picture),
        ):
            moments, _, _, report, _, _ = self.retrieve(
                "Find a red car while she discusses tides", Path("missing/source.mp4")
            )
        self.assertTrue(moments)
        self.assertEqual(report["workers"], 1)
        a, b = [e["tool"] for e in self.events("tool_end")]
        self.assertLessEqual(a["endedMs"], b["startedMs"])

    def test_registry_rejects_unknown_malformed_and_wrong_role(self):
        for name, argument in [
            ("render", "file"),
            ("search_transcript", " "),
            ("analyze_audio", "x" * 601),
            ("retrieve_dialogue", "outside"),
        ]:
            with self.assertRaises(ValueError):
                Call(name, argument)
        with self.assertRaises(TypeError):
            Call("search_transcript", {})
        handler = Mock()
        with self.assertRaises(ValueError):
            self.tools.invoke(
                Call("retrieve_dialogue", "after"), {"retrieve_dialogue": handler}
            )
        handler.assert_not_called()
        call = Call("analyze_audio", "volume")
        with self.assertRaises(ValueError):
            self.tools.batch([call, call], {})

    def test_scout_plan_controls_real_calls_and_invalid_plan_falls_back(self):
        plan = context.Expansion("tides", "moon", "moon diagram")
        for choice, expected in [
            ("1", (1, 0)),
            ("2", (0, 1)),
            ("3", (1, 1)),
            ("4", (0, 0)),
            ("render", (1, 1)),
        ]:
            self.model.choose.return_value = choice
            with (
                self.subTest(choice=choice),
                patch("pipeline.auto.transcript_hits", return_value=[self.seed]),
                patch("pipeline.auto.vision.search", return_value=self.picture),
                patch("pipeline.auto.context.expand", return_value=plan),
                patch(
                    "pipeline.auto.context.expand_speech", return_value=[self.seed]
                ) as expand,
                patch(
                    "pipeline.auto.agents.audio_rises", return_value=([], [])
                ) as audio,
            ):
                moments = self.retrieve(
                    "Find where she explains tides with an animation"
                )[0]
                self.assertTrue(moments)
                self.assertEqual((expand.call_count, audio.call_count), expected)
        self.assertEqual(len(self.events("tool_fallback")), 1)
        self.assertEqual(len(self.events("tool_plan")), 4)

    def test_required_failure_preserves_partial_evidence(self):
        with (
            patch("pipeline.auto.transcript_hits", return_value=[self.seed]),
            patch("pipeline.auto.vision.search", side_effect=TimeoutError),
        ):
            moments, _, _, report, _, note = self.retrieve(
                "Find a red car while she discusses tides"
            )
        self.assertFalse(moments)
        self.assertIn("visual", note)
        self.assertEqual(report["groups"]["transcript"][0]["start"], 10)
        self.assertEqual(report["errors"]["search_visual_frames"], "Timed out.")

    def test_optional_failure_keeps_literal_hits(self):
        self.model.choose.return_value = "3"
        with (
            patch("pipeline.auto.transcript_hits", return_value=[self.seed]),
            patch("pipeline.auto.vision.search", return_value=self.picture),
            patch(
                "pipeline.auto.context.expand",
                return_value=context.Expansion("tides", "moon", "moon diagram"),
            ),
            patch("pipeline.auto.context.expand_speech", side_effect=TimeoutError),
            patch("pipeline.auto.agents.audio_rises", side_effect=TimeoutError),
        ):
            moments = self.retrieve("Find where she explains tides with an animation")[
                0
            ]
        self.assertEqual(moments[0].items[0], self.seed)
        self.assertEqual(len(self.events("tool_error")), 2)

    def test_reaction_reuses_speech(self):
        self.words.return_value = [(10, 15, "Wow!")]
        with (
            patch("pipeline.auto.transcript_hits", return_value=[self.seed]),
            patch("pipeline.auto.agents.audio_rises", return_value=([12], [8])),
        ):
            moments = self.retrieve(
                "Find where she explains tides and the audience reacts"
            )[0]
        self.words.assert_called_once()
        self.assertIn("Wow!", moments[0].items[-1].description)

    def test_editor_lookup_is_one_shot_and_supplies_the_answer(self):
        first = Passage(10, 45, "Yes, they do.")
        earlier = Passage(6, 45, "Are there tides? Yes, they do.")
        cuts = {"original": first, "earlier": earlier}
        self.model.choose.side_effect = ["read_before", "earlier"]
        chosen = agents.edit(
            self.model,
            "tides",
            cuts,
            "",
            tools=self.tools,
            parts=[Passage(6, 9, "Are there tides?"), first],
            candidate=1,
        )
        self.assertEqual(chosen, earlier)
        second = self.model.choose.call_args.args
        self.assertEqual(second[2]["before_original"], "Are there tides?")
        self.assertNotIn("read_before", second[3])
        self.assertEqual(
            self.events("tool_end")[0]["tool"]["name"], "retrieve_dialogue"
        )

    def test_only_two_revisions(self):
        cuts = {
            "original": Passage(10, 55, "One."),
            "earlier": Passage(4, 55, "Two."),
            "trim_end": Passage(4, 48, "Three."),
        }
        self.model.choose.side_effect = [
            "original",
            "earlier",
            "earlier",
            "trim_end",
            "trim_end",
            "approve",
        ]
        with patch("pipeline.agents.alternatives", return_value=cuts):
            chosen = agents.edit_and_review(
                self.model, [], {}, cuts["original"], [], "test", 1, self.emit
            )
        self.assertEqual(chosen, cuts["trim_end"])
        self.assertEqual(
            set(self.model.choose.call_args.args[-1]), {"approve", "reject"}
        )
        self.assertEqual(self.model.choose.call_count, 6)
