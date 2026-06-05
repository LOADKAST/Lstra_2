import sys
from pathlib import Path

# Ensure src path is available for imports
WORKSPACE_ROOT = Path(__file__).resolve().parent
src_path = str(WORKSPACE_ROOT / "src")
if src_path not in sys.path:
    sys.path.insert(0, src_path)

from domain.routing import (
    DEFAULT_WEIGHTS_PATH,
    DEFAULT_EVENTS_PATH,
    DEFAULT_SOURCE_TAGS_PATH,
    PROTECTED_LEXICON,
    ROUTING_NOISE_TOKENS,
    CORRECTION_COMMAND_TO_INTENT,
    _utc_now_iso,
    _coerce_path,
    _atomic_write_text,
    _default_weights_payload,
    _normalize_weight_entry,
    _normalize_cycle_stats,
    load_weights,
    save_weights,
    normalize_phrase,
    _tokenize_words,
    phrase_contains_protected_tokens,
    is_noise_phrase,
    extract_query_terms,
    compute_intent_bias,
    normalize_tags,
    build_fallback_tags,
    seed_weights_from_tags,
    append_routing_event,
    mark_last_routing_event_correction,
    _read_and_clear_routing_events,
    _seed_or_boost_feedback_phrase,
    process_feedback_and_decay,
    load_source_tags,
    save_source_tags,
    upsert_source_tag_entry,
)
