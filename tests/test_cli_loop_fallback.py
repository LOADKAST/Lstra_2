import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from presentation.cli_loop import (
    _build_empty_synthesis_fallback,
    _should_override_denial_with_observations,
)


class TestCliLoopFallback(unittest.TestCase):
    def test_cortex_observation_fallback(self):
        observations = ["Cortex Retrieval:\nEntity: Astrology\n  - related_to -> Zodiac"]
        reply = _build_empty_synthesis_fallback(
            observations,
            "What do you know about astrology?",
        )
        self.assertIsNotNone(reply)
        self.assertIn("local Cortex knowledge base", reply)
        self.assertIn("Entity: Astrology", reply)

    def test_skill_output_fallback(self):
        observations = ["Skill Output (research_agent):\nStructured report."]
        reply = _build_empty_synthesis_fallback(observations, "research astrology")
        self.assertEqual(reply, "Structured report.")

    def test_empty_observations_returns_none(self):
        self.assertIsNone(_build_empty_synthesis_fallback([], "hello"))

    def test_denial_reply_is_overridden_when_cortex_data_exists(self):
        observations = [
            "Cortex Retrieval:\nMatched local sources from your Cortex library:\n"
            "1. The Astrology Book.txt"
        ]
        denial_reply = "I do not have a personal archive."
        self.assertTrue(
            _should_override_denial_with_observations(denial_reply, observations)
        )

    def test_denial_reply_not_overridden_for_empty_cortex(self):
        observations = ["Cortex Retrieval:\nCortex Graph is empty."]
        denial_reply = "I do not have access to a personal archive."
        self.assertFalse(
            _should_override_denial_with_observations(denial_reply, observations)
        )


if __name__ == "__main__":
    unittest.main()
