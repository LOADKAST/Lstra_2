# Astra 4.0 Framework: Architecture & Future Upgrade Roadmap

**Version:** 4.0 (Cognitive Autonomy Release)
**Last Updated:** June 2026
**Status:** Production — System is live and running.

---

## 1. Current Architectural State (The Production Baseline)

Astra 4.0 is a local, autonomous, self-improving AI operating system built on a strict Onion Architecture. The following represents the **actual deployed state** as of June 2026.

### 1.1 The Brain (Inference)

* **Active Model:** `Qwen3.5-9B-Q4_K_M.gguf` (quantized 4-bit, GGUF format)
* **Multimodal Projector:** `mmproj-Qwen3.5-9B-BF16.gguf` (vision weights loaded and active)
* **Context Window:** 44,576 tokens (full context, token guillotine disabled)
* **GPU Offload:** `-ngl 99` (all layers to GPU via llama.cpp CUDA backend)
* **Serving Port:** `8080` on `127.0.0.1` only (OpenAI-compatible API)
* **Temperature Profiles:** Routing (0.0), Casual chat (0.4), Technical (0.1), Creative (0.8), Auto-Coder base (0.2), Skill Forge passive (0.1), Skill Forge active (0.2)

### 1.2 The Router (Nervous System)

A three-tier classification pipeline:

1. **Reflex Arcs** — Hard-coded keyword matching (instant, no LLM cost). Example: "search the web" → `web_search` at 100% confidence, bypassing the AI entirely.
2. **Routing Weight Bias** — A learned probability matrix (`routing_weights.json`) that accumulates evidence over time. Phrases with weight ≥ 0.92 and ≥ 3 confirmed uses trigger hard-overrides without LLM involvement.
3. **LLM Structured Classification** — For ambiguous inputs, the AI produces a JSON classification with `intent`, `vibe`, `confidence`, and `reason` fields.

Current recognised intents: `casual_chat`, `web_search`, `query_cortex`, `traverse_graph`, `run_python`, `execute_dag`, `deep_think`, `memory_recall`, `system_command`, `ask_clarification`.

The routing weights system uses an event-sourced JSONL telemetry stream (`routing_events.jsonl`) and a decay/feedback processor that runs during every Dream Mode cycle.

### 1.3 The Memory (Hybrid Cortex)

A dual-layer persistent knowledge system:

* **Structural Layer:** `NetworkX` directed graph (`cortex_graph.json`) storing subject-predicate-object triplets. Nodes track `frequency` and `recency` timestamps. Spreading activation traverses 2 degrees of separation per query.
* **Semantic Layer:** `ChromaDB` persistent vector store (`data/cortex_store/`) using `all-MiniLM-L6-v2` ONNX embeddings (384 dimensions). Stores both raw text chunks (type: `chunk`) and graph entry-point nodes (type: `node`).
* **Catalog Layer:** `cortex_source_tags.json` — a fast-lookup index of every ingested document with its filename, content hash, summary, and topic tags. Powers instant "what do you have on X?" queries without full graph traversal.
* **Short-Term Memory:** Rolling 10-turn working memory buffer in `OrchestratorFacade.working_memory`.
* **Episodic Ledger:** `data/episodic_ledger.json` — self-reflection correction entries written by the Dream Monitor each idle cycle.
* **Core Memory Consolidation:** `HippocampusDaemon` (12-hour cycle) reads raw transcripts from `cortex_archive/`, extracts long-term preferences and constraints via LLM, and re-injects them as high-density Core Memory files back into the knowledge graph.

### 1.4 The Hands (Skills Library)

* All skills reside in `skills_library/` as paired `.py` + `.yaml` files.
* The `skill_factory.py` (root-level) is the sole authority for skill registration, validation, execution, and health tracking (success/failure counters, last error, SHA-256 hash).
* Every skill must expose a `run(args: dict)` entry point.
* All code passes a two-gate zero-trust validation pipeline: AST static security scan followed by a sandboxed dry-run execution.
* The `AutoCoder` daemon (Dream Mode) auto-repairs skills with `failure_count > 0` using an Actor-Critic loop with neuromodulation temperature adjustment.
* The `SkillForge` daemon (Dream Mode) auto-creates new skills from patterns detected in `sandbox_history.jsonl` when a task type recurs ≥ 3 times.
* JIT on-demand skill creation is available via `!forge <description>`.

### 1.5 The Orchestrator

`OrchestratorFacade` implements a multi-step agentic tool loop (max 5 iterations):
- Tool call validation via **Pydantic Gateway** (malformed calls bounce back to the LLM)
- `<think>` reasoning block stripping to prevent token bleed into tool arguments
- Anti-paralysis protocol (halts tool loop on empty Cortex responses)
- Skill Forge telemetry hook (logs successful sandbox runs to `sandbox_history.jsonl`)

### 1.6 The Daemon Suite (Full Inventory)

| Daemon | Trigger | Cycle | Primary Job |
|---|---|---|---|
| `CortexWatcher` | Orchestrator init | Every 3600s | Dropzone polling → knowledge graph ingestion |
| `DreamMonitor` | 10 min idle | Per idle block | Self-reflection, repair, forge, pre-cache |
| `HarvestCoordinator` | `main.py` boot | Every 4 hours | Entity resolution + Curiosity web harvesting |
| `HippocampusDaemon` | `main.py` boot | Every 12 hours | Transcript → Core Memory consolidation |
| `WebWatcherDaemon` | `main.py` boot | Every 6 hours | Proactive breaking-news alerts on top Cortex topics |
| `PredictiveEngine` | Dream Mode (04:00–12:00) | Once per day | Morning Brief pre-caching |
| `AutoCoder` | Dream Mode | Per idle block | Broken skill auto-repair |
| `SkillForge` | Dream Mode | Per idle block | Repetition-pattern tool synthesis |

### 1.7 The Cortex Visualizer

A **FastAPI/Uvicorn** web server runs on port `8081` as a daemon thread. It serves:
- `GET /` — A D3.js interactive knowledge graph dashboard (`index.html`)
- `GET /api/graph` — Live NetworkX graph exported in D3-compatible node-link JSON format

The visualizer is read-only and exposes no write endpoints. Access via `http://127.0.0.1:8081` while Astra is running.

### 1.8 The Knowledge Harvesting Pipeline

The `HarvestCoordinator` implements a sophisticated **Two-Phase Commit** entity resolution protocol:
- Generates merge proposals (`.pending`) using `EntityResolutionPipeline` (Jaccard similarity + semantic containment check)
- Auto-applies merges with confidence ≥ 0.95; quarantines merges with confidence 0.70–0.95 for HITL review
- Torn-commit recovery: detects `.processing` files on boot and performs deterministic graph rollback
- **Curiosity-Driven Harvesting:** After resolution, identifies "fringe nodes" (1 edge, connected to a core node with > 3 edges), silently searches the web for them, filters results through the Epistemological Filter (LLM-based fact extraction, zero-trust), and drops verified triplets into the dropzone

The `GapDiscoveryEngine` (in `application/discovery/`) monitors user query telemetry, detects topics with graph density < 2.0, and enqueues background research tasks — subject to a configurable daily budget cap ($1.00 USD default) and a domain allowlist (wikipedia.org, arxiv.org, bloomberg.com).

---

## 2. Completed Roadmap Items (Phase 1 → Phase 2 Transition)

The following items from the previous roadmap have been **fully implemented**:

| Initiative | Status | What Was Built |
|---|---|---|
| Onion Architecture | ✅ Complete | Full layer decoupling across domain/application/infrastructure/engines/presentation |
| Hybrid Memory (Cortex) | ✅ Complete | NetworkX graph + ChromaDB vector store, both persistent and queryable |
| Pydantic Gateway | ✅ Complete | All tool calls validated by typed schema before execution |
| Dream Monitor | ✅ Complete | Hardware-gated idle daemon with full maintenance sequence |
| AutoCoder (Self-Repair) | ✅ Complete | Actor-Critic loop with Neuromodulation temperature control |
| Skill Forge (Passive) | ✅ Complete | Repetition-heuristic pattern detection and permanent skill synthesis |
| Skill Forge (Active / JIT) | ✅ Complete | `!forge` command triggers immediate on-demand skill creation |
| Predictive Engine | ✅ Complete | Chronological Morning Brief pre-caching (04:00–noon gate) |
| Two-Phase Commit (Entity Resolution) | ✅ Complete | `HarvestCoordinator` + HITL quarantine + rollback |
| Curiosity-Driven Harvesting | ✅ Complete | Fringe node detection → web fetch → Epistemological Filter → dropzone |
| Hippocampus Memory Consolidation | ✅ Complete | 12-hour transcript-to-Core-Memory pipeline |
| WebWatcher (Proactive Alerts) | ✅ Complete | 6-hour breaking-news scan with CLI_QUEUE interrupt |
| Cortex Visualizer | ✅ Complete | FastAPI D3.js graph dashboard on port 8081 |
| Cognitive Lock | ✅ Complete | Mutual exclusion for LLM access across all background threads |
| Multimodal Vision Weights | ✅ Complete | `mmproj` loaded at boot, vision API path available |

---

## 3. Active Upgrade Roadmap: Phase 3 Frontiers

The infrastructure is now stable, self-correcting, and autonomously growing. Phase 3 development should target the following expansion vectors.

---

### Initiative A: OAuth Integration (Executive Assistant)

**Current State:** No integration with external personal data streams (email, calendar).
**Objective:** Connect Astra's local brain to the user's personal productivity ecosystem.

**Implementation Plan:**

1. **Token Manager** (`infrastructure/oauth_manager.py`): Implement a secure OAuth 2.0 token manager that handles Google/Microsoft token refresh cycles and stores encrypted credentials via a local secrets manager (do not store in `.env` for rotatable tokens).
2. **Email Skill** (`skills_library/read_emails.py` + `read_emails.yaml`): Read unread high-priority emails using the Gmail/Outlook API. Filter by sender, label, or keyword.
3. **Calendar Skill** (`skills_library/manage_calendar.py` + `manage_calendar.yaml`): Fetch today's events, create events, and add reminders.
4. **Morning Brief DAG Update** (`data/dag_templates.json`): Extend the `morning_brief` template to include:
   - Step 1: Fetch unread high-priority emails
   - Step 2: Fetch today's calendar events
   - Step 3: Fetch market data (existing)
   - Step 4: Synthesise a Markdown daily briefing

**Architectural note:** OAuth token storage must not use `skill_factory.py`'s restricted sandbox environment. The OAuth manager should live in `infrastructure/` and be passed to skills via a context object (not hardcoded imports), maintaining Onion Architecture purity.

---

### Initiative B: Gap Discovery Engine — Full Activation

**Current State:** `GapDiscoveryEngine` is scaffolded but the research task enqueuing is a stub (`# Example: run_skill(...)`).
**Objective:** Complete the execution path so detected knowledge gaps automatically trigger real background research.

**Implementation Plan:**

1. **Task Queue Connection** (`application/discovery/gap_discovery_engine.py`): Replace the stub with an actual call to `run_skill("web_search_skill", {"query": search_query})` or by dropping a structured command file into the dropzone.
2. **Budget Persistence:** Ensure `data/budget_tracker.json` is updated atomically (currently uses a raw `open()` call — replace with atomic write).
3. **Trigger Wiring:** Call `gap_discovery_engine.flag_gaps_and_research(recent_topics)` from the Orchestrator's post-turn hook, passing the extracted key topics from the user's recent queries.
4. **Domain Allowlist Expansion:** Make the allowlist (`wikipedia.org`, `arxiv.org`, `bloomberg.com`) configurable via `.env`.

---

### Initiative C: Swarm Architecture (Multi-Model Routing)

**Current State:** Single llama-server instance on port 8080. All intents use the same model.
**Objective:** Optimise VRAM and latency by routing different intent types to specialised model instances.

**Implementation Plan:**

1. **Multi-Server Bootstrap** (`main.py`): Extend `start_llm_server()` to accept a list of model configurations and launch one `llama-server.exe` process per model:
   - Port 8080: `Qwen3.5-9B` (heavy reasoning — `execute_dag`, `run_python`, `deep_think`, `query_cortex`)
   - Port 8082: Small fast model (e.g., `Llama-3-8B` or `Qwen2.5-3B`) — `casual_chat`, `ask_clarification`
2. **LLM Client Update** (`infrastructure/llm_client.py`): Add a `get_client(tier: str)` factory that returns the appropriate client for "heavy" or "light" tier.
3. **Router Matrix Update** (`application/intent_router.py`): After intent classification, select the appropriate model tier:
   - Light tier: `casual_chat`, `ask_clarification`
   - Heavy tier: all others
4. **Skill Manifest Tier Declaration**: Allow `skills_library/*.yaml` manifests to declare a `model_tier` field (`light` or `heavy`). The DAG executor uses this when invoking skills.
5. **Cognitive Lock Expansion**: The cognitive lock must become tier-aware — two light-tier calls can run simultaneously, but a heavy-tier call should lock the heavy model only.

---

### Initiative D: Persistent Conversation Memory (Cross-Session Context)

**Current State:** Working memory is in-process only (cleared on restart). Long-term memory exists in the Cortex but conversation history is not explicitly stored for recall.
**Objective:** Persist and recall structured conversation history across sessions.

**Implementation Plan:**

1. **Session Transcript Writer** (`infrastructure/cortex_db.py` or `presentation/cli_loop.py`): At the end of each conversation turn, append a structured transcript entry to `data/cortex_dropzone/transcript_<session_id>.txt`.
2. **Hippocampus Acceleration**: The existing `HippocampusDaemon` already processes archived transcripts — this wires the loop cleanly without new infrastructure.
3. **Explicit Memory Commands**: Add `/remember <fact>` as a hard-intercepted command in `nlp_parser.py` that immediately writes a Core Memory file directly to the dropzone (bypassing the 12-hour wait).
4. **Memory Injection**: In `OrchestratorFacade.process_turn()`, query the Cortex for the user's name, stated preferences, and active project goals before building the system prompt, injecting them as persistent context.

---

### Initiative E: Benchmarking & Regression Suite

**Current State:** `data/retrieval_goldset.json` exists but is empty. `.benchmarks/` directory exists. Several test files exist but coverage is partial.
**Objective:** Build an automated regression suite that runs after Dream Mode maintenance cycles to validate system integrity.

**Implementation Plan:**

1. **Retrieval Goldset** (`data/retrieval_goldset.json`): Populate with known-good query/answer pairs drawn from ingested documents.
2. **Routing Regression Test** (`tests/test_routing_regression.py`): Assert that the top-20 most common user query patterns still route to the correct intent after each routing weight decay cycle.
3. **Skill Health Check** (`tests/test_skill_health.py`): At the end of each AutoCoder cycle, assert that all skills with `failure_count == 0` still pass their sandbox dry-run.
4. **Dream Mode Hook**: Add a post-maintenance benchmark run as step 5 of the Dream Mode sequence in `dream_monitor.py`.

---

## 4. Developer Guidelines: How to Extend the Framework

### Adding a New Skill (Manual)

1. Write a Python execution file in `skills_library/my_new_tool.py`. It **must** define `def run(args: dict):` as the entry point.
2. Create a sibling YAML manifest `skills_library/my_new_tool.yaml` with fields: `name`, `filename`, `description`, `created_at`, `success_count: 0`, `failure_count: 0`, `last_error: ""`, `hash`.
3. `skill_factory.py` auto-discovers all YAML manifests in `skills_library/` on each call to `_load_manifest()`. No registration step required.

### Adding a New Skill (Automated)

Use `!forge <description>` from the CLI. The Skill Forge pipeline handles code generation, AST validation, sandbox dry-run, and registration automatically.

### Adding a New Workflow (DAG)

1. Open `data/dag_templates.json`.
2. Add a new JSON key (the workflow name) containing a `steps` array. Each step defines:
   - `name`: step identifier (used for variable referencing)
   - `skill`: name of the skill to call
   - `args`: dictionary of arguments, supporting `{{var}}` and `{{step_name.output}}` interpolation
3. The workflow is immediately callable via the CLI or the `DynamicDAGExecutor`.

### Adding a New Background Daemon

1. Create the daemon class in `src/application/` (or an appropriate subdirectory).
2. Implement either:
   - A synchronous `start_background_loop(interval_hours)` that spawns a daemon thread, or
   - An `async start_daemon(interval_hours)` for asyncio-based loops (wrapped in a thread in `main.py`)
3. Register it in `start_background_daemons()` in `main.py`.
4. If the daemon calls the LLM, it **must** use the cognitive lock.

### Infrastructure Safety Rules

* **No Hardcoded Secrets:** All API keys and secrets must be in `.env`. Use `os.environ.get()` in infrastructure clients.
* **Strict Layer Imports:** `src/domain/` must never import from `src/infrastructure/`. Use constructor dependency injection.
* **Atomic Writes:** Any code that writes persistent state must use write-to-temp-then-`os.replace()`. Direct writes to target files are prohibited.
* **Cognitive Lock:** Any code that calls the LLM from a background thread must use `acquire_llm_lock(blocking=True)` / `release_llm_lock()` with a `finally` guard.
* **Root Module Stability:** Do not move `skill_factory.py`, `routing_weights.py`, or `skill_context.py` into `src/`. Their root-level location is load-order critical.
* **Test-Driven NLP:** If you add a new heuristic to `nlp_parser.py`, add a corresponding test to `tests/`.
