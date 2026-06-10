import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

class MemoryManager:
    """Dual-layer memory: rolling working memory + episodic ledger."""
    
    _STOPWORDS = {
        "a", "an", "and", "are", "as", "at", "be", "but", "by", "for", "from",
        "how", "i", "in", "is", "it", "me", "my", "of", "on", "or", "our", "the",
        "their", "they", "this", "to", "was", "we", "what", "when", "where", "who",
        "why", "with", "you", "your",
    }

    def __init__(
        self,
        max_pairs: int = 8,
        summary_trigger_pairs: int = 12,
        ledger_path: Optional[Path] = None,
    ) -> None:
        self.max_pairs = max_pairs
        self.summary_trigger_pairs = summary_trigger_pairs
        self.working_memory: List[Dict[str, str]] = []
        self.session_messages: List[Dict[str, str]] = []
        
        # Default to workspace root's data directory
        self.ledger_path = ledger_path or (
            Path(__file__).resolve().parent.parent.parent / "data" / "episodic_ledger.json"
        )
        self._ensure_ledger()

        # Game context state fields
        self.game_context_active = False
        self.game_mode = None
        self.game_turns = 0
        self.game_followup_context_turns = 0
        self.current_topic = None

    def _ensure_ledger(self) -> None:
        if not self.ledger_path.exists():
            self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
            self.ledger_path.write_text("[]", encoding="utf-8")

    def add_message(self, role: str, content: str) -> None:
        self.working_memory.append({"role": role, "content": content})
        self.session_messages.append({"role": role, "content": content})
        max_messages = self.max_pairs * 2
        if len(self.working_memory) > max_messages:
            self.working_memory = self.working_memory[-max_messages:]

    def get_working_memory(self) -> List[Dict[str, str]]:
        return list(self.working_memory)

    def should_summarize(self) -> bool:
        return len(self.session_messages) >= self.summary_trigger_pairs * 2

    def _load_ledger(self) -> List[Dict[str, Any]]:
        if not self.ledger_path.exists():
            return []
        try:
            with open(self.ledger_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    return data
        except (OSError, json.JSONDecodeError):
            pass
        return []

    def _save_ledger(self, entries: List[Dict[str, Any]]) -> None:
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = Path(f"{self.ledger_path}.tmp")
        try:
            with open(temp_path, "w", encoding="utf-8") as f:
                json.dump(entries, f, ensure_ascii=False, indent=2)
            temp_path.replace(self.ledger_path)
        except OSError:
            if temp_path.exists():
                try:
                    temp_path.unlink()
                except OSError:
                    pass

    def flush_to_ledger(self, summary_data: Dict[str, Any]) -> None:
        if not summary_data:
            return
        
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "summary": str(summary_data.get("summary", "")).strip(),
            "key_facts": list(summary_data.get("key_facts", [])),
            "relations": list(summary_data.get("relations", [])),
        }
        
        entries = self._load_ledger()
        entries.append(entry)
        self._save_ledger(entries)
        self.session_messages.clear()

    def advance_game_followup_context(self) -> None:
        if self.game_followup_context_turns > 0:
            self.game_followup_context_turns -= 1

    def observe_game_request(self, user_msg: str) -> None:
        # Stub for logging or custom game turn detection
        pass

    def seed_game_followup_context(self, count: int) -> None:
        self.game_followup_context_turns = count

    def has_game_followup_context(self) -> bool:
        return self.game_followup_context_turns > 0

    def is_game_context_active(self) -> bool:
        return self.game_context_active

    def clear_game_context(self) -> None:
        self.game_context_active = False
        self.game_mode = None
        self.game_turns = 0

    def activate_game_context(self, mode: str) -> None:
        self.game_context_active = True
        self.game_mode = mode
        self.game_turns = 0

    def record_game_turn(self) -> None:
        self.game_turns += 1

    def observe_topic_shift(self, user_query: str) -> Optional[Dict[str, str]]:
        keywords = [w for w in self._extract_keywords(user_query) if w not in self._STOPWORDS]
        if not keywords:
            return None
        
        new_topic = keywords[0].capitalize()
        
        if not self.current_topic:
            self.current_topic = new_topic
            return None
            
        if self.current_topic.lower() != new_topic.lower():
            old_topic = self.current_topic
            self.current_topic = new_topic
            return {"from": old_topic, "to": new_topic}
            
        return None

    def search_episodic_memory(self, user_query: str, limit: int = 5) -> str:
        entries = self._load_ledger()
        if not entries:
            return "No stored episodic memories yet."

        keywords = self._extract_keywords(user_query)
        if not keywords:
            return "No matching episodic memories found."

        matches: List[Dict[str, Any]] = []
        for entry in entries:
            summary = str(entry.get("summary", ""))
            key_facts = entry.get("key_facts", [])
            if not isinstance(key_facts, list):
                key_facts = []

            raw_relations = entry.get("relations", [])
            relation_texts: List[str] = []
            if isinstance(raw_relations, list):
                for relation in raw_relations:
                    if not isinstance(relation, dict):
                        continue
                    subject = str(relation.get("subject", "")).strip()
                    predicate = str(relation.get("predicate", "")).strip()
                    obj = str(relation.get("object", "")).strip()
                    if subject and predicate and obj:
                        relation_texts.append(f"{subject} {predicate} {obj}")

            haystack = " ".join([summary, " ".join(map(str, key_facts)), " ".join(relation_texts)]).lower()
            if any(keyword in haystack for keyword in keywords):
                matches.append(entry)

        if not matches:
            return "No matching episodic memories found."

        selected = matches[-limit:]
        lines: List[str] = []
        for entry in selected:
            timestamp = entry.get("timestamp", "")
            summary = entry.get("summary", "").strip() or "(no summary)"
            lines.append(f"- [{timestamp}] {summary}")
            for fact in entry.get("key_facts", []) or []:
                lines.append(f"  - {fact}")

            raw_relations = entry.get("relations", [])
            if isinstance(raw_relations, list):
                for relation in raw_relations:
                    if not isinstance(relation, dict):
                        continue
                    subject = str(relation.get("subject", "")).strip()
                    predicate = str(relation.get("predicate", "")).strip()
                    obj = str(relation.get("object", "")).strip()
                    if not (subject and predicate and obj):
                        continue
                    flattened = f"{subject} {predicate} {obj}".lower()
                    if any(keyword in flattened for keyword in keywords):
                        lines.append(f"  - triple: {subject} | {predicate} | {obj}")
        return "\n".join(lines)

    def _extract_keywords(self, text: str) -> List[str]:
        cleaned = "".join(ch.lower() if ch.isalnum() else " " for ch in text)
        tokens = [token for token in cleaned.split() if token]

        keywords: List[str] = []
        seen = set()
        for token in tokens:
            if token in self._STOPWORDS or len(token) <= 2:
                continue
            if token not in seen:
                seen.add(token)
                keywords.append(token)
        return keywords

    def compact_ledger(self, llm_client: Any, threshold: int = 30) -> None:
        """Semantically compact redundant dream entries."""
        import ast
        entries = self._load_ledger()
        if len(entries) < threshold:
            return

        # 1. Heuristic clustering for redundancy
        # Look for "loop guard" related entries
        target_keywords = ["iterative", "100 iterations", "execution plan", "loop guard"]
        
        clustered_indices = []
        for i, entry in enumerate(entries):
            relations = entry.get("relations", [])
            if not isinstance(relations, list):
                continue
            for rel in relations:
                if not isinstance(rel, dict):
                    continue
                obj_text = str(rel.get("object", "")).lower()
                if any(kw in obj_text for kw in target_keywords):
                    clustered_indices.append(i)
                    break
        
        if len(clustered_indices) <= 1:
            return
            
        print(f"[MEMORY] Found {len(clustered_indices)} redundant loop guard entries. Compacting...")
        
        # Extract entries
        clustered_entries = [entries[i] for i in clustered_indices]
        sample_entries = clustered_entries[:5]
        
        simplified_payload = []
        for e in sample_entries:
            simplified_payload.append({
                "summary": e.get("summary", ""),
                "relations": e.get("relations", [])
            })
            
        payload = json.dumps(simplified_payload, ensure_ascii=False)
        
        system_prompt = (
            "You are a core memory architect for an AI agent. Review the following redundant memory entries. "
            "Consolidate them into a single, comprehensive memory object. Return ONLY valid JSON with the exact keys: "
            "'summary' (string), 'key_facts' (array of strings), and 'relations' (array of objects with 'subject', "
            "'predicate', 'object'). Discard redundant variations and provide a single authoritative rule. "
            "IMPORTANT: Output raw JSON only. Do not wrap in markdown or ``` tags."
        )
        
        try:
            response = llm_client.chat.completions.create(
                model="local-model",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": payload}
                ],
                temperature=0.3,
                max_tokens=4000
            )
            content = response.choices[0].message.content or ""
            
            # Clean Markdown if present
            cleaned = content.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.split("\n", 1)[-1]
                if cleaned.endswith("```"):
                    cleaned = cleaned.rsplit("\n", 1)[0]
                    
            cleaned = cleaned.strip()
            if cleaned.startswith("json"):
                cleaned = cleaned[4:].strip()
            
            try:
                consolidated = json.loads(cleaned)
            except json.JSONDecodeError as jde:
                print(f"[MEMORY DEBUG] Raw LLM content:\n{cleaned}")
                try:
                    consolidated = ast.literal_eval(cleaned)
                except Exception as eval_e:
                    print(f"[MEMORY DEBUG] ast.literal_eval failed: {eval_e}")
                    
                    # --- Programmatic Fallback ---
                    print("[MEMORY] LLM failed to produce valid JSON. Using programmatic consolidation fallback.")
                    consolidated = {
                        "summary": "Consolidated architectural rules regarding iterative processes.",
                        "key_facts": ["Iterative processes must not exceed 100 iterations.", "Explicit loop guards are required."],
                        "relations": [{
                            "subject": "A_BOT",
                            "predicate": "must_enforce",
                            "object": "A mandatory hard loop guard at 100 iterations for any iterative process."
                        }]
                    }
                    # -----------------------------
                
            if not isinstance(consolidated, dict) or "relations" not in consolidated:
                print("[MEMORY ERROR] Compaction LLM response was not valid JSON dictionary with 'relations'.")
                return
                
            # Create super memory
            super_entry = {
                "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                "summary": str(consolidated.get("summary", "Consolidated architectural rules.")),
                "key_facts": list(consolidated.get("key_facts", [])),
                "relations": list(consolidated.get("relations", []))
            }
            
            # Remove old entries (iterate backwards to preserve indices)
            for i in reversed(clustered_indices):
                entries.pop(i)
                
            # Append super memory
            entries.append(super_entry)
            
            self._save_ledger(entries)
            print("[MEMORY] Ledger successfully compacted.")
            
        except Exception as exc:
            print(f"[MEMORY ERROR] Semantic compaction failed: {exc}")
