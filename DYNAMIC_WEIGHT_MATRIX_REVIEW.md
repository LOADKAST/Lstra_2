# Dynamic Weight Matrix Review (Pre-Implementation)

## Goal

Review the proposed **Dynamic Heuristic Matrix / routing weight system** against the current `Astra_2` codebase, identify implementation fit and missing pieces, and provide an improved blueprint **before any runtime feature implementation**.

---

## Scope of code review

Reviewed files:

- `main.py`
- `Cortex.py`
- `DreamMode.py`
- `web_engine.py`
- `episodic_ledger.json` (current data shape)

No production behavior changes were made in this review step (this document is design-only).

---

## Executive verdict

Your concept is strong and fully implementable in this codebase.

It can deliver:

- faster, more stable intent routing,
- adaptive behavior from user corrections,
- lower dependency on LLM-only routing for obvious domains.

However, several critical gaps must be addressed for safety and quality (collision handling, learning signal quality, drift control, and observability).

---

## Current architecture (what exists today)

### Routing pipeline (`main.py`)

- `semantic_route(...)` at `main.py:373`
- Main execution loop at `main.py:798`
- Startup ingest call at `main.py:804`
- Tool execution branches:
  - `query_cortex` at `main.py:890`
  - `web_search` at `main.py:895`
  - `run_python` at `main.py:913`

Current router already has:

- hard command overrides (`exit`, `/ingest`),
- rule-based phrase overrides,
- LLM JSON router fallback,
- confidence threshold fallback to `ask_clarification`.

### Cortex ingestion (`Cortex.py`)

- Manifest load/save (`_load_manifest`, `_save_manifest`) at `Cortex.py:39`, `Cortex.py:84`
- Sliding-window chunking (`_chunk_text`) at `Cortex.py:118`
- Ingestion flow (`absorb_directory`) at `Cortex.py:216`
- Retrieval (`query_cortex`) at `Cortex.py:406`

Current ingest already tracks indexed/skipped/failed files and supports batched Chroma upserts.

### Dream mode (`DreamMode.py`)

- Ledger load/save at `DreamMode.py:21`, `DreamMode.py:33`
- Daemon class `DreamMonitor` at `DreamMode.py:42`
- Reflection triple generation at `DreamMode.py:126`
- Dream cycle write at `DreamMode.py:165`

Current Dream mode writes reflection entries to `episodic_ledger.json`, but does **not** currently update routing weights.

---

## Gap analysis (what is missing to implement your concept safely)

1. **No weight store exists yet**
   - No `routing_weights.json` file/schema/versioning today.

2. **No auto-tag extraction pipeline exists**
   - `Cortex.py` indexes chunks but does not classify topical tags.

3. **No correction signal pipeline exists**
   - Ledger entries are dream reflections; no explicit route success/failure event schema.

4. **No conflict resolver for mixed intents**
   - Queries like “python weather scraper” need weighted arbitration between `run_python` and `web_search`.

5. **No anti-drift controls**
   - Without decay/clamp/min-evidence, weights can overfit from sparse signals.

6. **No observability for routing bias decisions**
   - Need trace logs indicating which keyword/weight caused bias and by how much.

7. **No atomic write policy for new weight artifacts**
   - Must avoid JSON corruption under concurrent reads/writes.

8. **No cold-start backfill strategy**
   - Existing corpus can seed weights automatically; currently absent.

---

## Improved architecture (gap-filled design)

### 1) Weight registry file (versioned)

Create `routing_weights.json` with explicit metadata and evidence tracking.

```json
{
  "version": 1,
  "updated_at": "2026-05-27T00:00:00Z",
  "entries": {
    "psychology": {
      "target_intent": "query_cortex",
      "weight": 0.95,
      "evidence_count": 12,
      "source": "auto_tagger",
      "last_updated": "2026-05-27T00:00:00Z"
    },
    "weather": {
      "target_intent": "web_search",
      "weight": 0.99,
      "evidence_count": 18,
      "source": "feedback",
      "last_updated": "2026-05-27T00:00:00Z"
    }
  }
}
```

### 2) Route event telemetry (new)

Create append-only `routing_events.jsonl` for learning-grade signals:

- user_query
- selected_intent
- final_intent_used
- correction_detected (bool)
- correction_target_intent (optional)
- timestamp

This is cleaner than trying to infer corrections from free text summaries.

### 3) Auto-tagger output store (new)

Create `cortex_store/source_tags.json` to persist tags by source file:

- source file name
- extracted tags
- confidence per tag
- last indexed hash

This prevents repeating expensive tag extraction every boot.

### 4) Weighted router layer

Add a **pre-router bias stage** before LLM routing:

- Parse user query into normalized unigrams/bigrams/trigrams.
- Match against `routing_weights.json` entries.
- Compute best intent bias score.

Decision policy (recommended):

- `score >= 0.92`: hard override intent (except system commands).
- `0.75 <= score < 0.92`: pass a lightweight system hint to router.
- `< 0.75`: no bias; continue normal routing.

### 5) Dream-mode learning loop

Dream mode should consume `routing_events.jsonl` since last checkpoint and:

- increase weights for successful predicted intent,
- decrease weights for corrected misroutes,
- decay stale entries over time.

---

## Proposed update rules (safe defaults)

### Positive reinforcement

- if predicted intent used successfully and no correction: `+0.02`

### Negative reinforcement

- if correction indicates different intent: `-0.05`

### Clamps

- minimum weight: `0.20`
- maximum weight: `0.99`

### Confidence stabilization

- require `evidence_count >= 3` before allowing hard override

### Time decay

- multiply weight by `0.995` daily if entry unused

---

## Implementation plan (recommended)

## Phase 0 — Foundation (new utility module)

Create `routing_weights.py` with:

- `load_weights()` / `save_weights()` (atomic temp-file replace)
- `extract_query_terms(query)`
- `compute_intent_bias(query)`
- `apply_feedback(events)`
- `seed_from_tags(tags)`

## Phase 1 — Auto-Tagger & Weight Generator (your Step 1)

Touch points:

- `Cortex.py` (`absorb_directory`) to emit/update tags for newly indexed files
- `DreamMode.py` (`run_dream_cycle`) to process feedback events and adjust weights

Behavior:

- when new source indexed, generate candidate tags from:
  - filename,
  - early chunk sample,
  - optional domain lexicon.
- map tags to default intents (`query_cortex` first for local-doc topics).

## Phase 2 — Weighted Router (your Step 2)

Touch point:

- `main.py` (`semantic_route`) to call bias function before LLM fallback.

Behavior:

- preserve all existing hard overrides (`exit`, `/ingest`, etc.).
- run weighted bias stage.
- if mid-score, inject one short internal hint string; do not spam prompt.

---

## Exact insertion points

- `main.py:373` (`semantic_route`) — add pre-router weighted bias check.
- `main.py:798` loop — emit route outcome events to `routing_events.jsonl`.
- `Cortex.py:216` (`absorb_directory`) — call tag extraction and seed weights for newly indexed/changed files.
- `DreamMode.py:165` (`run_dream_cycle`) — consume route events and adjust matrix.

---

## Improvements over original concept (applied to design)

1. **Versioned schema** for future-safe upgrades.
2. **Evidence counters** to avoid one-shot overfitting.
3. **Hard-override threshold gate** to prevent aggressive misrouting.
4. **Decay mechanism** to avoid stale bias lock-in.
5. **Append-only route telemetry** instead of fuzzy ledger parsing.
6. **Atomic JSON writes** for corruption resistance.
7. **Per-source tag cache** to avoid repeated extraction cost.
8. **Conflict policy** for mixed-intent prompts.
9. **Observability hooks** to explain why a weighted bias fired.
10. **Backfill strategy** to seed weights from existing indexed corpus.

---

## Risk register + mitigations

- **Risk:** false keyword collisions (e.g., “python” in biology context)  
  **Mitigation:** require n-gram + confidence + evidence_count.

- **Risk:** runaway bias loops  
  **Mitigation:** clamp, decay, minimum evidence before hard override.

- **Risk:** user correction ambiguity  
  **Mitigation:** explicit correction event schema (not just natural-language guessing).

- **Risk:** extra latency in routing  
  **Mitigation:** in-memory cache of weights + lightweight term matching.

---

## Validation plan (before/after rollout)

Because this repo currently has no dedicated test suite, add targeted tests/scripts for:

1. weight file load/save + corruption fallback
2. deterministic query→bias resolution
3. feedback update math and clamp bounds
4. router behavior under:
   - high-confidence bias,
   - mid-confidence hint,
   - no bias
5. dream-cycle learning pass updates matrix without breaking ledger

---

## Recommended deliverables for implementation phase

New files:

- `routing_weights.py`
- `routing_weights.json`
- `routing_events.jsonl` (append-only)
- `cortex_store/source_tags.json`

Modified files:

- `main.py`
- `Cortex.py`
- `DreamMode.py`

---

## Final recommendation

Proceed with **Step 1 first** (Auto-Tagger + Weight Generator), but with the above safeguards baked in from day one.

This gives you the adaptive “weak system” you want while preventing brittle routing behavior.
