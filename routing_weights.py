import json
import os
import re
import threading
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

_RW_LOCK = threading.RLock()

DEFAULT_WEIGHTS_PATH = Path(__file__).resolve().with_name("routing_weights.json")
DEFAULT_EVENTS_PATH = Path(__file__).resolve().with_name("routing_events.jsonl")
DEFAULT_SOURCE_TAGS_PATH = Path(__file__).resolve().parent / "cortex_store" / "source_tags.json"

PROTECTED_LEXICON = {
    "python",
    "script",
    "run",
    "code",
    "execute",
    "web",
    "search",
    "google",
    "ddgs",
    "wikipedia",
    "exit",
    "quit",
    "clear",
    "help",
}

ROUTING_NOISE_TOKENS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "but",
    "by",
    "for",
    "from",
    "had",
    "has",
    "have",
    "he",
    "her",
    "here",
    "hers",
    "him",
    "his",
    "how",
    "i",
    "in",
    "is",
    "it",
    "its",
    "me",
    "my",
    "of",
    "on",
    "or",
    "our",
    "she",
    "that",
    "the",
    "their",
    "them",
    "there",
    "they",
    "this",
    "to",
    "was",
    "we",
    "what",
    "when",
    "where",
    "who",
    "why",
    "with",
    "you",
    "your",
}

CORRECTION_COMMAND_TO_INTENT = {
    "!cortex": "query_cortex",
    "!search": "web_search",
    "!python": "run_python",
    "!memory": "memory_recall",
    "!think": "deep_think",
    "!chat": "casual_chat",
}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _coerce_path(path: Optional[Path | str], default_path: Path) -> Path:
    if path is None:
        return default_path
    return Path(path)


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = Path(f"{path}.tmp")
    temp_path.write_text(text, encoding="utf-8")
    os.replace(temp_path, path)


def _default_weights_payload() -> Dict[str, Any]:
    return {
        "version": 2,
        "updated_at": _utc_now_iso(),
        "entries": {},
        "last_cycle_stats": {
            "processed_events": 0,
            "positive_updates": 0,
            "negative_updates": 0,
            "boosted_updates": 0,
            "purged_entries": 0,
            "last_processed_at": "",
        },
    }


def _normalize_weight_entry(entry: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    try:
        target_intent = str(entry.get("target_intent", "")).strip()
        weight = float(entry.get("weight", 0.0))
        evidence_count = int(entry.get("evidence_count", 0))
        source = str(entry.get("source", "unknown")).strip() or "unknown"
        last_updated = str(entry.get("last_updated", "")).strip() or _utc_now_iso()
    except (TypeError, ValueError):
        return None

    if not target_intent:
        return None

    return {
        "target_intent": target_intent,
        "weight": max(0.0, min(1.0, weight)),
        "evidence_count": max(0, evidence_count),
        "source": source,
        "last_updated": last_updated,
    }


def _normalize_cycle_stats(stats: Any) -> Dict[str, Any]:
    base = {
        "processed_events": 0,
        "positive_updates": 0,
        "negative_updates": 0,
        "boosted_updates": 0,
        "purged_entries": 0,
        "last_processed_at": "",
    }
    if not isinstance(stats, dict):
        return base

    for key in [
        "processed_events",
        "positive_updates",
        "negative_updates",
        "boosted_updates",
        "purged_entries",
    ]:
        try:
            base[key] = max(0, int(stats.get(key, 0)))
        except (TypeError, ValueError):
            base[key] = 0

    base["last_processed_at"] = str(stats.get("last_processed_at", "")).strip()
    return base


def load_weights(weights_path: Optional[Path | str] = None) -> Dict[str, Any]:
    path = _coerce_path(weights_path, DEFAULT_WEIGHTS_PATH)

    with _RW_LOCK:
        if not path.exists():
            payload = _default_weights_payload()
            _atomic_write_text(path, json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
            return payload

        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            payload = _default_weights_payload()
            _atomic_write_text(path, json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
            return payload

        if not isinstance(raw, dict):
            payload = _default_weights_payload()
            _atomic_write_text(path, json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
            return payload

        entries_in = raw.get("entries", {})
        entries_out: Dict[str, Dict[str, Any]] = {}
        if isinstance(entries_in, dict):
            for phrase, entry in entries_in.items():
                if not isinstance(phrase, str) or not isinstance(entry, dict):
                    continue
                normalized_phrase = normalize_phrase(phrase)
                if not normalized_phrase:
                    continue
                normalized_entry = _normalize_weight_entry(entry)
                if normalized_entry is None:
                    continue
                entries_out[normalized_phrase] = normalized_entry

        payload = {
            "version": int(raw.get("version", 2)) if isinstance(raw.get("version", 2), int) else 2,
            "updated_at": str(raw.get("updated_at", _utc_now_iso())),
            "entries": entries_out,
            "last_cycle_stats": _normalize_cycle_stats(raw.get("last_cycle_stats", {})),
        }
        return payload


def save_weights(payload: Dict[str, Any], weights_path: Optional[Path | str] = None) -> None:
    path = _coerce_path(weights_path, DEFAULT_WEIGHTS_PATH)
    normalized = load_weights(path)

    entries_in = payload.get("entries", {})
    entries_out: Dict[str, Dict[str, Any]] = {}
    if isinstance(entries_in, dict):
        for phrase, entry in entries_in.items():
            if not isinstance(phrase, str) or not isinstance(entry, dict):
                continue
            normalized_phrase = normalize_phrase(phrase)
            if not normalized_phrase:
                continue
            normalized_entry = _normalize_weight_entry(entry)
            if normalized_entry is None:
                continue
            entries_out[normalized_phrase] = normalized_entry

    normalized["version"] = int(payload.get("version", normalized.get("version", 2)))
    normalized["updated_at"] = str(payload.get("updated_at", _utc_now_iso()))
    normalized["entries"] = entries_out
    normalized["last_cycle_stats"] = _normalize_cycle_stats(
        payload.get("last_cycle_stats", normalized.get("last_cycle_stats", {}))
    )

    with _RW_LOCK:
        _atomic_write_text(path, json.dumps(normalized, ensure_ascii=False, indent=2, sort_keys=True))


def normalize_phrase(text: str) -> str:
    lowered = text.lower().strip()
    lowered = re.sub(r"[^a-z0-9\s]", " ", lowered)
    lowered = re.sub(r"\s+", " ", lowered).strip()
    return lowered


def _tokenize_words(text: str) -> List[str]:
    normalized = normalize_phrase(text)
    if not normalized:
        return []
    return [token for token in normalized.split(" ") if token]


def phrase_contains_protected_tokens(phrase: str) -> bool:
    tokens = _tokenize_words(phrase)
    return any(token in PROTECTED_LEXICON for token in tokens)


def is_noise_phrase(phrase: str) -> bool:
    tokens = _tokenize_words(phrase)
    if not tokens:
        return True

    if len(tokens) == 1 and (tokens[0] in ROUTING_NOISE_TOKENS or len(tokens[0]) <= 2):
        return True

    if all(token in ROUTING_NOISE_TOKENS for token in tokens):
        return True

    return False


def extract_query_terms(query: str, max_n: int = 3) -> List[str]:
    words = _tokenize_words(query)
    if not words:
        return []

    terms: List[str] = []
    seen = set()

    for n in range(max_n, 0, -1):
        for i in range(0, len(words) - n + 1):
            phrase = " ".join(words[i : i + n])
            if is_noise_phrase(phrase):
                continue
            if phrase_contains_protected_tokens(phrase):
                continue
            if phrase in seen:
                continue
            seen.add(phrase)
            terms.append(phrase)
    return terms


def compute_intent_bias(
    query: str,
    *,
    weights_payload: Optional[Dict[str, Any]] = None,
    weights_path: Optional[Path | str] = None,
) -> Optional[Dict[str, Any]]:
    payload = weights_payload or load_weights(weights_path)
    entries = payload.get("entries", {})
    if not isinstance(entries, dict):
        return None

    best_match: Optional[Dict[str, Any]] = None

    for phrase in extract_query_terms(query, max_n=3):
        raw_entry = entries.get(phrase)
        if not isinstance(raw_entry, dict):
            continue
        entry = _normalize_weight_entry(raw_entry)
        if entry is None:
            continue

        candidate = {
            "phrase": phrase,
            "target_intent": entry["target_intent"],
            "weight": float(entry["weight"]),
            "evidence_count": int(entry["evidence_count"]),
            "source": entry["source"],
        }

        if best_match is None:
            best_match = candidate
            continue

        candidate_key: Tuple[float, int, int] = (
            candidate["weight"],
            candidate["evidence_count"],
            len(candidate["phrase"].split(" ")),
        )
        best_key: Tuple[float, int, int] = (
            float(best_match["weight"]),
            int(best_match["evidence_count"]),
            len(str(best_match["phrase"]).split(" ")),
        )
        if candidate_key > best_key:
            best_match = candidate

    return best_match


def normalize_tags(tags: Iterable[str], max_tags: int = 4) -> List[str]:
    cleaned: List[str] = []
    seen = set()

    for raw_tag in tags:
        if not isinstance(raw_tag, str):
            continue
        phrase = normalize_phrase(raw_tag)
        if not phrase:
            continue
        if is_noise_phrase(phrase):
            continue
        if phrase_contains_protected_tokens(phrase):
            continue
        if phrase in seen:
            continue
        seen.add(phrase)
        cleaned.append(phrase)
        if len(cleaned) >= max_tags:
            break

    return cleaned


def build_fallback_tags(filename: str, text_excerpt: str, max_tags: int = 4) -> List[str]:
    candidates: List[str] = []

    file_phrase = normalize_phrase(Path(filename).stem.replace("_", " ").replace("-", " "))
    if file_phrase:
        candidates.append(file_phrase)

    words = _tokenize_words(text_excerpt)
    if words:
        bigrams = [" ".join(words[i : i + 2]) for i in range(0, max(0, len(words) - 1))]
        trigrams = [" ".join(words[i : i + 3]) for i in range(0, max(0, len(words) - 2))]
        freq = Counter(bigrams + trigrams)
        for phrase, _count in freq.most_common(20):
            candidates.append(phrase)

    normalized = normalize_tags(candidates, max_tags=max_tags)
    return normalized


def seed_weights_from_tags(
    tags: Iterable[str],
    *,
    target_intent: str = "query_cortex",
    initial_weight: float = 0.75,
    evidence_count: int = 1,
    source: str = "auto_tagger",
    weights_path: Optional[Path | str] = None,
) -> int:
    payload = load_weights(weights_path)
    entries = payload.get("entries", {})
    if not isinstance(entries, dict):
        entries = {}
        payload["entries"] = entries

    created_count = 0
    initial_weight = max(0.20, min(0.99, float(initial_weight)))
    evidence_count = max(1, int(evidence_count))

    for tag in normalize_tags(tags, max_tags=32):
        existing = entries.get(tag)
        if isinstance(existing, dict):
            continue
        entries[tag] = {
            "target_intent": target_intent,
            "weight": initial_weight,
            "evidence_count": evidence_count,
            "source": source,
            "last_updated": _utc_now_iso(),
        }
        created_count += 1

    if created_count > 0:
        payload["updated_at"] = _utc_now_iso()
        save_weights(payload, weights_path)

    return created_count


def append_routing_event(
    *,
    user_query: str,
    selected_intent: str,
    final_intent_used: str,
    correction_detected: bool = False,
    correction_target: Optional[str] = None,
    success_detected: bool = False,
    events_path: Optional[Path | str] = None,
) -> None:
    path = _coerce_path(events_path, DEFAULT_EVENTS_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)

    event = {
        "timestamp": _utc_now_iso(),
        "user_query": user_query,
        "selected_intent": selected_intent,
        "final_intent_used": final_intent_used,
        "correction_detected": bool(correction_detected),
        "correction_target": correction_target,
        "success_detected": bool(success_detected),
    }

    with _RW_LOCK:
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")


def mark_last_routing_event_correction(
    correction_target: str,
    events_path: Optional[Path | str] = None,
) -> bool:
    path = _coerce_path(events_path, DEFAULT_EVENTS_PATH)
    if not path.exists():
        return False

    with _RW_LOCK:
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            return False

        if not lines:
            return False

        last_index = len(lines) - 1
        while last_index >= 0:
            raw_line = lines[last_index].strip()
            if not raw_line:
                last_index -= 1
                continue
            try:
                payload = json.loads(raw_line)
            except (json.JSONDecodeError, TypeError, ValueError):
                last_index -= 1
                continue
            if not isinstance(payload, dict):
                last_index -= 1
                continue

            payload["correction_detected"] = True
            payload["correction_target"] = correction_target
            payload["corrected_at"] = _utc_now_iso()
            lines[last_index] = json.dumps(payload, ensure_ascii=False)
            _atomic_write_text(path, "\n".join(lines) + "\n")
            return True

        return False


def _read_and_clear_routing_events(
    events_path: Optional[Path | str] = None,
) -> List[Dict[str, Any]]:
    """Atomically read and clear routing telemetry events."""
    path = _coerce_path(events_path, DEFAULT_EVENTS_PATH)

    with _RW_LOCK:
        if not path.exists():
            _atomic_write_text(path, "")
            return []

        try:
            raw_content = path.read_text(encoding="utf-8")
        except OSError:
            _atomic_write_text(path, "")
            return []

        # Clear immediately to avoid double-processing.
        _atomic_write_text(path, "")

    events: List[Dict[str, Any]] = []
    for raw_line in raw_content.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        try:
            payload = json.loads(line)
        except (json.JSONDecodeError, TypeError, ValueError):
            continue
        if isinstance(payload, dict):
            events.append(payload)

    return events


def _seed_or_boost_feedback_phrase(
    entries: Dict[str, Dict[str, Any]],
    phrase: str,
    target_intent: str,
) -> None:
    """Seed or boost an entry for a correction target intent."""
    now = _utc_now_iso()
    existing = entries.get(phrase)
    normalized = _normalize_weight_entry(existing) if isinstance(existing, dict) else None

    if normalized is None:
        entries[phrase] = {
            "target_intent": target_intent,
            "weight": 0.75,
            "evidence_count": 1,
            "source": "feedback",
            "last_updated": now,
        }
        return

    if normalized["target_intent"] == target_intent:
        normalized["weight"] = min(0.99, float(normalized["weight"]) + 0.08)
        normalized["evidence_count"] = max(1, int(normalized["evidence_count"]) + 1)
    else:
        normalized["target_intent"] = target_intent
        normalized["weight"] = min(0.99, max(0.75, float(normalized["weight"]) + 0.08))
        normalized["evidence_count"] = max(1, int(normalized["evidence_count"]) + 1)

    normalized["source"] = "feedback"
    normalized["last_updated"] = now
    entries[phrase] = normalized


def process_feedback_and_decay(
    *,
    weights_path: Optional[Path | str] = None,
    events_path: Optional[Path | str] = None,
) -> Dict[str, int]:
    """Process routing telemetry, apply reinforcement math, decay, and purge.

    Behavior:
    - Atomically read + clear events from routing_events.jsonl.
    - Apply correction-driven penalties and correction-target seed/boost.
    - Apply success-driven positive reinforcement.
    - Apply global stale decay and purge entries below threshold.
    """
    with _RW_LOCK:
        payload = load_weights(weights_path)
        entries_in = payload.get("entries", {})
        entries: Dict[str, Dict[str, Any]] = {}
        if isinstance(entries_in, dict):
            for phrase, entry in entries_in.items():
                if not isinstance(phrase, str) or not isinstance(entry, dict):
                    continue
                normalized_phrase = normalize_phrase(phrase)
                if not normalized_phrase:
                    continue
                normalized_entry = _normalize_weight_entry(entry)
                if normalized_entry is None:
                    continue
                entries[normalized_phrase] = normalized_entry

        events = _read_and_clear_routing_events(events_path)

        processed_events = 0
        positive_updates = 0
        negative_updates = 0
        boosted_updates = 0

        for event in events:
            if not isinstance(event, dict):
                continue

            processed_events += 1
            user_query = str(event.get("user_query", "")).strip()
            selected_intent = str(event.get("selected_intent", "")).strip()
            final_intent_used = str(event.get("final_intent_used", "")).strip()
            correction_detected = bool(event.get("correction_detected", False))
            correction_target = str(event.get("correction_target", "") or "").strip()
            success_detected = bool(event.get("success_detected", False))
            phrases = extract_query_terms(user_query)
            if not phrases:
                continue

            if correction_detected:
                for phrase in phrases:
                    existing = entries.get(phrase)
                    if not isinstance(existing, dict):
                        continue
                    normalized = _normalize_weight_entry(existing)
                    if normalized is None:
                        continue
                    if normalized["target_intent"] == selected_intent:
                        normalized["weight"] = max(0.20, float(normalized["weight"]) - 0.08)
                        normalized["source"] = "feedback"
                        normalized["last_updated"] = _utc_now_iso()
                        entries[phrase] = normalized
                        negative_updates += 1

                if correction_target:
                    for phrase in phrases:
                        _seed_or_boost_feedback_phrase(entries, phrase, correction_target)
                        boosted_updates += 1

            elif success_detected:
                if final_intent_used not in {
                    "casual_chat",
                    "web_search",
                    "memory_recall",
                    "query_cortex",
                    "run_python",
                    "deep_think",
                }:
                    continue

                for phrase in phrases:
                    existing = entries.get(phrase)
                    _seed_or_boost_feedback_phrase(entries, phrase, final_intent_used)
                    if isinstance(existing, dict):
                        positive_updates += 1
                    else:
                        boosted_updates += 1

        PROTECTED_KEYWORDS = {"python", "search", "cortex", "memory", "skills"}
        MIN_WEIGHT_FLOOR = 0.40

        purged_entries = 0
        for phrase in list(entries.keys()):
            normalized = _normalize_weight_entry(entries.get(phrase, {}))
            if normalized is None:
                entries.pop(phrase, None)
                purged_entries += 1
                continue

            # Skip decay completely for critical core system phrases
            if phrase not in PROTECTED_KEYWORDS:
                decayed_weight = float(normalized["weight"]) * 0.995
                
                # Enforce a hard floor instead of purging the entry
                normalized["weight"] = max(MIN_WEIGHT_FLOOR, decayed_weight)
                normalized["last_updated"] = _utc_now_iso()
            
            entries[phrase] = normalized

        payload["entries"] = entries
        payload["updated_at"] = _utc_now_iso()
        payload["last_cycle_stats"] = {
            "processed_events": processed_events,
            "positive_updates": positive_updates,
            "negative_updates": negative_updates,
            "boosted_updates": boosted_updates,
            "purged_entries": purged_entries,
            "last_processed_at": _utc_now_iso(),
        }
        save_weights(payload, weights_path)

        return {
            "processed_events": processed_events,
            "positive_updates": positive_updates,
            "negative_updates": negative_updates,
            "boosted_updates": boosted_updates,
            "purged_entries": purged_entries,
        }


def load_source_tags(source_tags_path: Optional[Path | str] = None) -> Dict[str, Dict[str, Any]]:
    path = _coerce_path(source_tags_path, DEFAULT_SOURCE_TAGS_PATH)

    with _RW_LOCK:
        if not path.exists():
            _atomic_write_text(path, json.dumps({}, ensure_ascii=False, indent=2, sort_keys=True))
            return {}

        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            _atomic_write_text(path, json.dumps({}, ensure_ascii=False, indent=2, sort_keys=True))
            return {}

        if not isinstance(raw, dict):
            _atomic_write_text(path, json.dumps({}, ensure_ascii=False, indent=2, sort_keys=True))
            return {}

        clean: Dict[str, Dict[str, Any]] = {}
        for filename, entry in raw.items():
            if not isinstance(filename, str) or not isinstance(entry, dict):
                continue
            clean[filename] = {
                "hash": str(entry.get("hash", "")),
                "summary": str(entry.get("summary", "")),
                "tags": normalize_tags(entry.get("tags", []), max_tags=12),
                "processed_at": str(entry.get("processed_at", "")) or _utc_now_iso(),
            }
        return clean


def save_source_tags(
    source_tags: Dict[str, Dict[str, Any]],
    source_tags_path: Optional[Path | str] = None,
) -> None:
    path = _coerce_path(source_tags_path, DEFAULT_SOURCE_TAGS_PATH)

    clean: Dict[str, Dict[str, Any]] = {}
    for filename, entry in source_tags.items():
        if not isinstance(filename, str) or not isinstance(entry, dict):
            continue
        clean[filename] = {
            "hash": str(entry.get("hash", "")),
            "summary": str(entry.get("summary", "")),
            "tags": normalize_tags(entry.get("tags", []), max_tags=12),
            "processed_at": str(entry.get("processed_at", "")) or _utc_now_iso(),
        }

    with _RW_LOCK:
        _atomic_write_text(path, json.dumps(clean, ensure_ascii=False, indent=2, sort_keys=True))


def upsert_source_tag_entry(
    *,
    filename: str,
    file_hash: str,
    summary: str,
    tags: Iterable[str],
    source_tags_path: Optional[Path | str] = None,
) -> None:
    source_tags = load_source_tags(source_tags_path)
    source_tags[filename] = {
        "hash": file_hash,
        "summary": summary.strip(),
        "tags": normalize_tags(tags, max_tags=12),
        "processed_at": _utc_now_iso(),
    }
    save_source_tags(source_tags, source_tags_path)
