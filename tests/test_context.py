"""Stage 1.5 checks use synthetic source times, with no NASA labels."""

import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np

from pipeline import context
from pipeline.agents import AgentUnavailable
from pipeline.auto import retrieve
from pipeline.multimodal import Evidence, fuse
from pipeline.vision import guided_shortlist


class ContextTests(unittest.TestCase):
    def test_only_broad_illustrated_topics_need_expansion(self):
        for prompt in (
            "Find where she explains how tides work with an animation.",
            "Find the explanation of tides with a visual example.",
            "Show me how the machine works.",
        ):
            self.assertTrue(context.needs_context(prompt))
        for prompt in (
            "Find where she explains ocean tides",
            "Find the animation of the planet",
            "Show me where they talk about keyboards",
            "Find the white keyboard while she explains the price",
            "Find the animation of a bicycle while she explains gravity",
            'Find where she says "gravity" with a diagram',
        ):
            self.assertFalse(context.needs_context(prompt))
        self.assertEqual(
            context.literal_topic("she explains how tides work using an animation"),
            "how tides work",
        )

    def test_rejects_invalid_plans_and_limits_keywords_to_source(self):
        model = Mock()
        data = ("Explain with a visual example", "tides", ["The moon causes tides."])
        for response in [
            {"related": "tides", "visual": "a diagram of tides", "time": 25},
            {"related": "moon", "visual": ""},
            {"related": "coffee", "visual": "coffee beans"},
            {"related": True, "visual": "moon"},
        ]:
            model.structured.return_value = response
            with self.assertRaises(AgentUnavailable):
                context.expand(model, *data)
        model.structured.return_value = {
            "related": "tides moon unicorn",
            "visual": "a diagram of tides",
        }
        result = context.expand(model, *data)
        self.assertEqual(result.related, "tides moon")
        self.assertEqual(result.topic, "tides")

    def test_guided_shortlist_skips_distant_high_scores(self):
        times = np.array([1, 20, 22, 28, 50, 65, 100, 120, 150, 165])
        vectors = np.array([[[i / 10.0, 0], [0, 1.0]] for i in range(len(times))])
        query = np.array([1.0, 0])
        self.assertEqual(
            guided_shortlist(times, vectors, query, [(19, 29), (45, 51)]),
            [(28, 0), (22, 0), (50, 0)],
        )

    def test_optional_energy_never_replaces_a_required_match(self):
        speech = Evidence("transcript", 20, 25, 0.5, "topic", "id")
        frame = Evidence("visual", 28, 28, 0.29, "shot", "id")
        peak = Evidence("audio", 21, 21.5, 12, "rise", "id")
        far = Evidence("audio", 80, 80.5, 40, "rise", "id")
        base = fuse([[speech], [frame]])[0]
        supported = fuse([[speech], [frame]], [far, peak])[0]
        self.assertGreater(supported.score, base.score)
        self.assertEqual(supported.support, peak)
        self.assertEqual(base.items, supported.items)
        self.assertEqual(fuse([[speech], [frame]], [far]), [base])
        self.assertFalse(fuse([[speech], []], [peak]))
        self.assertFalse(fuse([[speech], [frame], [far]]))

    @patch("pipeline.auto.agents.audio_rises", return_value=([], []))
    @patch("pipeline.auto.vision.search")
    @patch("pipeline.auto.transcript_hits")
    def test_optional_vs_required_audio_and_offline_expansion(
        self, transcript, visual, audio
    ):
        transcript.return_value = [
            Evidence("transcript", 20, 25, 0.52, "ocean tides.", "id")
        ]
        visual.return_value = {
            "frames": 40,
            "guidedFrames": 9,
            "matches": [{"time": 22, "score": 0.31, "image": "thumb"}],
        }
        model = Mock()
        model.structured.side_effect = AgentUnavailable("offline")

        def run(prompt):
            return retrieve(
                {"prompt": prompt, "id": "id"},
                None,
                Path("test.mp4"),
                80,
                Mock(return_value=[(20, 25, "ocean tides.")]),
                Mock(),
                Mock(),
                Mock(),
                model,
            )

        q = "Find where she explains ocean tides with an animation"
        moments, _, _, report, _, _ = run(q)
        self.assertTrue(moments)
        self.assertTrue(report["routes"][-1]["optional"])
        self.assertNotIn("expansion", report)
        self.assertEqual(visual.call_args.kwargs["ranges"], [(12, 33)])
        self.assertFalse(run(q + " and the volume rises")[0])
        transcript.return_value = []
        visual.reset_mock()
        audio.reset_mock()
        model.reset_mock()
        result = run(q)
        self.assertFalse(result[0])
        self.assertIn("transcript", result[-1])
        visual.assert_not_called()
        audio.assert_not_called()
        model.structured.assert_not_called()
