import unittest
from unittest.mock import Mock, patch

from pipeline.agents import AgentUnavailable, Model, orchestrate, review
from pipeline.selection import Passage, windows


class HandoffTest(unittest.TestCase):
    def setUp(self):
        self.parts = [
            Passage(i * 5, i * 5 + 4.9, f"Here is the spoken line number {i}.")
            for i in range(25)
        ]
        self.options = windows(self.parts, 125, (30, 60))
        self.first = self.options[3, 11]
        self.last = self.options[15, 23]
        self.events = []

    def run_team(self, decisions, count=1):
        model = Mock()

        def choose(role, instruction, data, choices):
            response = next(decisions)
            if isinstance(response, Exception):
                raise response
            self.assertIn(response, choices)
            return response

        model.choose.side_effect = choose
        return orchestrate(
            model,
            self.parts,
            self.options,
            [(self.first, "First"), (self.last, "Last")],
            [],
            {"count": count, "prompt": "interesting moments", "bounds": [30, 60]},
            lambda *args, **kwargs: self.events.append((args, kwargs)),
        )

    def test_revision_then_approval(self):
        picks = self.run_team(iter(["1", "original", "earlier", "earlier", "approve"]))
        self.assertLess(picks[0][0].start, self.first.start)
        self.assertEqual(picks[0][2], 1)
        self.assertEqual(
            [e[0][:2] for e in self.events][2:5],
            [("Editor", "Reviewer"), ("Reviewer", "Editor"), ("Editor", "Reviewer")],
        )

    def test_rejection_sends_next_candidate_to_scout(self):
        picks = self.run_team(
            iter(["1", "original", "reject", "1", "original", "approve"])
        )
        self.assertEqual(picks[0][0], self.last)
        self.assertEqual(picks[0][2], 2)

    def test_success_survives_later_failure(self):
        picks = self.run_team(
            iter(["1", "original", "approve", AgentUnavailable("Offline")]), 2
        )
        self.assertEqual(len(picks), 1)
        self.assertEqual(self.events[-1][1]["kind"], "unavailable")

    def test_reply_requires_the_question(self):
        previous = Passage(10, 13, "Should we call the car?")
        reply = Passage(15, 55, "Yeah, wait a minute.")
        complete = Passage(9, 55, "Should we call the car? Yeah, wait a minute.")
        revisions = {
            "earlier": {
                "original": complete,
                "partial": Passage(12, 55, "the car? Yeah"),
            }
        }
        decision, _ = review(Mock(), "funny", [previous, reply], reply, revisions)
        self.assertEqual(decision, "earlier")
        self.assertEqual(revisions["earlier"], {"original": complete})

    def test_missing_model_allows_fallback(self):
        self.assertEqual(self.run_team(iter([AgentUnavailable("Offline")])), [])

    @patch("pipeline.agents.urlopen")
    def test_unknown_decision_rejected(self, request):
        request.return_value.__enter__.return_value.read.return_value = (
            b'{"message":{"content":"{}"}}'
        )
        with self.assertRaises(AgentUnavailable):
            Model(1).choose("Reviewer", "", {}, ["approve", "reject"])
