import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from infrastructure.cortex_db import CortexGraphDB


class TestCortexDbCatalogFallback(unittest.TestCase):
    def test_catalog_query_returns_astrology_titles_even_with_empty_graph(self):
        tmp_path = Path(tempfile.mkdtemp())
        db = CortexGraphDB(
            store_path=str(tmp_path / "store"),
            graph_path=str(tmp_path / "graph.json"),
        )

        source_tags_path = tmp_path / "cortex_source_tags.json"
        source_tags_path.write_text(
            json.dumps(
                {
                    "The Astrology Book.txt": {
                        "summary": "A classic intro to astrology.",
                        "tags": ["astrology", "book"],
                    },
                    "The Only Astrology Book You'll Ever Need (7Summits).txt": {
                        "summary": "Popular astrology reference.",
                        "tags": ["astrology", "book"],
                    },
                    "Functional Python Programming.txt": {
                        "summary": "Programming text.",
                        "tags": ["python", "book"],
                    },
                }
            ),
            encoding="utf-8",
        )
        db.source_tags_path = source_tags_path

        result = db.query_cortex("what books do you have on astrology")

        self.assertIn("Matched local sources", result)
        self.assertIn("The Astrology Book.txt", result)
        self.assertIn("The Only Astrology Book You'll Ever Need (7Summits).txt", result)

    def test_empty_graph_without_matching_catalog_keeps_empty_message(self):
        tmp_path = Path(tempfile.mkdtemp())
        db = CortexGraphDB(
            store_path=str(tmp_path / "store"),
            graph_path=str(tmp_path / "graph.json"),
        )

        source_tags_path = tmp_path / "cortex_source_tags.json"
        source_tags_path.write_text(
            json.dumps(
                {
                    "Functional Python Programming.txt": {
                        "summary": "Programming text.",
                        "tags": ["python", "book"],
                    }
                }
            ),
            encoding="utf-8",
        )
        db.source_tags_path = source_tags_path

        result = db.query_cortex("what books do you have on astrology")
        self.assertEqual(result, "Cortex Graph is empty.")

    def test_detail_query_prefers_exact_title_and_summary(self):
        tmp_path = Path(tempfile.mkdtemp())
        db = CortexGraphDB(
            store_path=str(tmp_path / "store"),
            graph_path=str(tmp_path / "graph.json"),
        )

        source_tags_path = tmp_path / "cortex_source_tags.json"
        source_tags_path.write_text(
            json.dumps(
                {
                    "The Astrology Book.txt": {
                        "summary": "James R. Lewis overview of astrology traditions.",
                        "tags": ["astrology", "book"],
                    },
                    "The Only Astrology Book You'll Ever Need (7Summits).txt": {
                        "summary": "Popular astrology reference.",
                        "tags": ["astrology", "book"],
                    },
                    "The Spirit of International Law.txt": {
                        "summary": "A legal text with many mentions about broader context and more discussion.",
                        "tags": ["international law", "book"],
                    },
                }
            ),
            encoding="utf-8",
        )
        db.source_tags_path = source_tags_path

        result = db.query_cortex("tell me more about The Astrology Book?")

        self.assertIn("Top local match: The Astrology Book.txt", result)
        self.assertIn("Summary excerpt:", result)
        self.assertIn("James R. Lewis", result)
        self.assertNotIn("The Spirit of International Law", result)


if __name__ == "__main__":
    unittest.main()
