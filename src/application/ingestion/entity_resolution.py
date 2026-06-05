import re
import uuid
import json
from typing import List, Dict, Any, Tuple

class EntityResolutionPipeline:
    """
    Pre-Ingestion Entity Resolution Pipeline.
    Applies string normalization & token matching, then semantic clustering.
    """
    def __init__(self):
        self.confidence_threshold = 0.95

    def _normalize_string(self, text: str) -> str:
        """Strict String Normalization"""
        text = text.lower().strip()
        text = re.sub(r'[^a-z0-9\s]', '', text)
        return text

    def _tokenize(self, text: str) -> set:
        return set(self._normalize_string(text).split())

    def _heuristic_match(self, entity1: str, entity2: str) -> float:
        """Token-based Jaccard similarity."""
        set1 = self._tokenize(entity1)
        set2 = self._tokenize(entity2)
        if not set1 or not set2:
            return 0.0
        intersection = set1.intersection(set2)
        union = set1.union(set2)
        return len(intersection) / len(union)

    def _llm_semantic_analysis(self, entity1: str, entity2: str) -> float:
        """
        Mock LLM call for semantic entity clustering.
        In production, this would hit the local LLM.
        """
        # A simple fallback when LLM is unavailable: check if one contains another
        if entity1 in entity2 or entity2 in entity1:
            return 0.96
        return 0.0

    def resolve_entities(self, active_graph_nodes: List[str], new_entities: List[str]) -> Dict[str, Any]:
        """
        Generates an isolated transaction report (merge_proposal.json).
        """
        proposal = {
            "merge_transaction_id": str(uuid.uuid4()),
            "timestamp": None,  # To be set by coordinator
            "approved_merges": [],
            "held_for_review": []
        }

        for new_ent in new_entities:
            best_match = None
            best_score = 0.0

            for active_ent in active_graph_nodes:
                if active_ent == new_ent:
                    continue
                score = self._heuristic_match(active_ent, new_ent)
                if score < 0.8:
                    # Try semantic check if heuristic is low but potentially related
                    score = max(score, self._llm_semantic_analysis(active_ent, new_ent))

                if score > best_score:
                    best_score = score
                    best_match = active_ent

            if best_match and best_score >= self.confidence_threshold:
                proposal["approved_merges"].append({
                    "source_entity": new_ent,
                    "target_entity": best_match,
                    "confidence": best_score
                })
            elif best_match and best_score >= 0.7:
                proposal["held_for_review"].append({
                    "source_entity": new_ent,
                    "target_entity": best_match,
                    "confidence": best_score
                })

        return proposal
