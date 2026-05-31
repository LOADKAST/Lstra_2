import unittest
import sys
from pathlib import Path

# Add src to sys path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from presentation.nlp_parser import _rewrite_explicit_web_search, _rewrite_domain_cortex_override

class TestNLPParser(unittest.TestCase):
    def test_domain_cortex_override(self):
        query1 = "tell me about my astrology chart"
        rewritten, log = _rewrite_domain_cortex_override(query1)
        self.assertEqual(rewritten, "!cortex tell me about my astrology chart")
        self.assertIsNotNone(log)

        query2 = "what is the current weather"
        rewritten, log = _rewrite_domain_cortex_override(query2)
        self.assertEqual(rewritten, query2)
        self.assertIsNone(log)

    def test_explicit_web_search(self):
        query1 = "search for agentic AI"
        rewritten, log = _rewrite_explicit_web_search(query1)
        self.assertEqual(rewritten, "!search agentic AI")
        self.assertIsNotNone(log)

        query2 = "google python recursion limit"
        rewritten, log = _rewrite_explicit_web_search(query2)
        self.assertEqual(rewritten, "!search python recursion limit")
        self.assertIsNotNone(log)
        
        query3 = "who won the superbowl"
        rewritten, log = _rewrite_explicit_web_search(query3)
        self.assertEqual(rewritten, "!search who won the superbowl")
        self.assertIsNotNone(log)

if __name__ == "__main__":
    unittest.main()
