import unittest
import sys
import json
import tempfile
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from domain.memory import MemoryManager

class MockLLMResponse:
    def __init__(self, content):
        self.message = type('Message', (), {'content': content})()
        self.choices = [type('Choice', (), {'message': self.message})()]

class MockLLMClients:
    def __init__(self, return_val):
        self.return_val = return_val
        self.chat = type('Chat', (), {
            'completions': type('Completions', (), {
                'create': lambda *args, **kwargs: MockLLMResponse(self.return_val)
            })()
        })()

class TestMemoryCompaction(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()
        self.ledger_path = Path(self.tmp_dir) / "episodic_ledger.json"
        self.mm = MemoryManager(ledger_path=self.ledger_path)

    def test_compaction_does_not_run_below_threshold(self):
        # Seed only 2 entries
        entries = [
            {"timestamp": "2026-05-30T10:00:00Z", "summary": "test 1", "key_facts": [], "relations": []},
            {"timestamp": "2026-05-30T11:00:00Z", "summary": "test 2", "key_facts": [], "relations": []}
        ]
        self.mm._save_ledger(entries)
        
        mock_client = MockLLMClients("")
        self.mm.compact_ledger(mock_client, threshold=3)
        
        # Verify ledger still has 2 entries (compaction skipped)
        self.assertEqual(len(self.mm._load_ledger()), 2)

    def test_compaction_runs_above_threshold_and_replaces_entries(self):
        # Seed 3 entries matching compaction triggers
        entries = [
            {
                "timestamp": "2026-05-30T10:00:00Z",
                "summary": "First run did not finish because of iterative loop.",
                "key_facts": [],
                "relations": [{"subject": "system", "predicate": "reached", "object": "iterative loop of 100 iterations"}]
            },
            {
                "timestamp": "2026-05-30T11:00:00Z",
                "summary": "Second run hit loop guard.",
                "key_facts": [],
                "relations": [{"subject": "run", "predicate": "halted by", "object": "loop guard at 100 iterations"}]
            },
            {
                "timestamp": "2026-05-30T12:00:00Z",
                "summary": "Unrelated fact.",
                "key_facts": [],
                "relations": [{"subject": "fact", "predicate": "is", "object": "unrelated"}]
            }
        ]
        self.mm._save_ledger(entries)
        
        llm_json = {
            "summary": "Unified loop guard limit of 100 iterations.",
            "key_facts": ["Iterative process hit 100 iterations limit."],
            "relations": [{"subject": "system", "predicate": "enforces", "object": "loop guard at 100 iterations"}]
        }
        mock_client = MockLLMClients(json.dumps(llm_json))
        
        self.mm.compact_ledger(mock_client, threshold=2)
        
        # Compaction should run and replace the 2 matched entries with the consolidated one
        new_entries = self.mm._load_ledger()
        self.assertEqual(len(new_entries), 2)  # 1 unrelated + 1 consolidated super entry
        self.assertEqual(new_entries[1]["summary"], "Unified loop guard limit of 100 iterations.")
        self.assertEqual(new_entries[0]["summary"], "Unrelated fact.")

if __name__ == "__main__":
    unittest.main()
