# Astra 4.0 Codebase & Directory Architecture Rules

This document outlines the strict organizational design, directory tracking rules, component layers, and workflow execution protocols for the Astra 4.0 framework. All future modifications, modules, and skills must strictly comply with these structural mandates.

**Version:** 4.0 (Astra Cognitive Autonomy Release)
**Last Updated:** June 2026

---

## I. Directory Architecture & Layer Map

Astra 4.0 utilizes a highly decoupled, strict **Onion Architecture** designed to isolate core business rules from infrastructure mechanisms and presentation clients.

```
Astra_2/
├── .gitignore                  → Excludes secrets, local models, VENV, and data cache
├── .env                        → Environment variables and external API keys
├── main.py                     → System bootstrap: starts LLM server, wires all
│                                 background daemons, launches Cortex Visualizer,
│                                 and transfers control to CLI presentation layer
├── app.py                      → Secondary web UI entry-point (Chainlit context)
├── skill_factory.py            → Root-level skill registry: save/load/run/validate skills
├── skill_bridge.py             → Bridge adapter between legacy skill calls and the factory
├── skill_context.py            → Per-session context objects for skill execution
├── routing_weights.py          → Routing weight management: decay, feedback, persistence
├── routing_weights.json        → (data/) Self-correcting phrase-intent weight matrix
├── routing_events.jsonl        → (root) Live routing telemetry JSONL stream
├── data/                       → Authoritative state storage directory
│   ├── cortex_store/           → ChromaDB persistent vector binary store
│   ├── cortex_graph.json       → NetworkX knowledge graph (node-link format)
│   ├── cortex_manifest.json    → Per-document ingestion metadata registry
│   ├── cortex_provenance.json  → SHA-256 file-hash deduplication ledger
│   ├── cortex_source_tags.json → Auto-tagging index for catalog-style lookups
│   ├── cortex_dropzone/        → Hot-folder: drop .txt/.md files for passive ingestion
│   ├── cortex_archive/         → Post-ingestion archive of processed documents
│   │   └── consolidated/       → Post-Hippocampus-processed transcript archive
│   ├── cortex_error/           → Failed-ingestion quarantine folder
│   ├── proposals/              → Two-phase commit ledger for entity resolution merges
│   │   ├── *.pending           → Dry-run merge proposals awaiting approval
│   │   ├── *.processing        → In-flight merge commits (torn-commit recovery target)
│   │   ├── archive/            → Completed merge proposals (30-day TTL cleanup)
│   │   └── quarantine/         → HITL-flagged merges held for human review
│   ├── dag_templates.json      → Validated multi-step workflow blueprints
│   ├── episodic_ledger.json    → Long-term self-reflection and correction entries
│   ├── sandbox_history.jsonl   → Skill Forge telemetry: task + code execution log
│   ├── routing_weights.json    → Live phrase-intent probability weight matrix
│   ├── routing_events.jsonl    → Routing telemetry event stream
│   ├── last_predictive_run.json→ Predictive Engine: daily pre-cache state marker
│   ├── skills_manifest.json    → Mirror of skills_library YAML metadata
│   ├── game_state.json         → Game Engine persistent state
│   ├── todo_list.json          → Todo Engine persistent state
│   ├── embedding_spec.json     → Active embedding model specification record
│   └── workflows/              → Extended workflow output storage
├── skills_library/             → Modular, sandboxed skill code and manifests
│   ├── *.py                    → Isolated skill execution scripts (must define run(args))
│   └── *.yaml                  → Per-skill metadata manifests (auto-discovered)
├── sandbox/                    → Transient execution arena for one-off Python scripts
│   └── run_<uuid>.py           → Ephemeral scripts (auto-deleted after execution)
├── tests/                      → Verification suite for routing and logic guards
├── docs/                       → System documentation
└── src/                        → Core system source code (Onion Architecture)
    ├── domain/                 → Pure business rules, schemas, entities, data models
    │   ├── routing.py          → Routing weight logic, intent bias computation
    │   └── schemas.py          → Pydantic tool call schemas (Pydantic Gateway)
    ├── application/            → Service orchestrators, daemons, and DAG engines
    │   ├── orchestrator.py     → OrchestratorFacade: multi-step tool loop controller
    │   ├── intent_router.py    → Semantic route classifier + all tool handler functions
    │   ├── dream_monitor.py    → DreamMonitor: idle-time cognitive maintenance daemon
    │   ├── auto_coder.py       → AutoCoder: Actor-Critic skill self-repair daemon
    │   ├── skill_forge.py      → SkillForge: repetition-heuristic tool synthesis daemon
    │   ├── predictive_engine.py→ PredictiveEngine: chronological pre-cache scheduler
    │   ├── dag_executor.py     → DynamicDAGExecutor: JSON-defined workflow runner
    │   ├── background_worker.py→ Generic background task runner utilities
    │   ├── ingestion/          → Pre-ingestion knowledge processing pipeline
    │   │   ├── harvest_coordinator.py → HarvestCoordinator: 4-hour entity resolution
    │   │   │                            + Curiosity-driven web exploration daemon
    │   │   ├── entity_resolution.py   → EntityResolutionPipeline: Jaccard + semantic
    │   │   │                            merge proposal generator
    │   │   └── hippocampus.py         → HippocampusDaemon: 12-hour transcript
    │   │                               consolidation into Core Memory files
    │   ├── discovery/          → Autonomous knowledge gap detection
    │   │   └── gap_discovery_engine.py → GapDiscoveryEngine: sparse-node detection
    │   │                                 + budget-gated background research trigger
    │   └── sandbox/            → (runtime) Ephemeral script execution arena
    ├── infrastructure/         → Concrete external clients, databases, and servers
    │   ├── cortex_db.py        → CortexGraphDB: hybrid NetworkX + ChromaDB memory store
    │   ├── cortex_extractor.py → CortexExtractor: LLM-driven triplet extraction from text
    │   ├── cortex_watcher.py   → CortexWatcher: hourly dropzone polling daemon
    │   ├── cognitive_lock.py   → Mutual exclusion lock for LLM access (threading safety)
    │   ├── llm_client.py       → OpenAI-compatible local LLM client (llama.cpp server)
    │   └── web_watcher.py      → WebWatcherDaemon: proactive breaking-news scanner;
    │                             hosts the global CLI_QUEUE for async UI interrupts
    ├── engines/                → Specialized logical processing sub-systems
    │   ├── web_engine.py       → WebEngine: live web search + persistent connection pool
    │   ├── finance_engine.py   → FinanceEngine: financial data retrieval and analysis
    │   ├── news_engine.py      → NewsEngine: structured news feed aggregation
    │   ├── game_engine.py      → GameEngine: interactive game state management
    │   └── todo_engine.py      → TodoEngine: persistent task list management
    └── presentation/           → User interfaces, CLI run-loops, and input parsers
        ├── cli_loop.py         → Primary interactive CLI run-loop and response renderer
        ├── nlp_parser.py       → Language Interceptor: bang-command pre-processor
        ├── visualizer_server.py→ FastAPI/Uvicorn Cortex graph visualizer (port 8081)
        └── index.html          → D3.js knowledge graph visualization dashboard
```

### Dependency Rules (The Architectural Ring)

* **Inward Flow Only:** Outer layers may import from inner layers, but inner layers **must never** import from outer layers.
* **Domain Isolation:** Code residing in `src/domain/` must remain completely pure and isolated from database, file-system, or LLM-client implementations.
* **Dependency Injection:** To bridge layer boundaries, pass structural objects (such as the LLM client, `CortexGraphDB`, or `WebEngine` instances) downward into dependent components as constructor arguments.
* **Root-Level Modules:** `skill_factory.py`, `skill_bridge.py`, `skill_context.py`, and `routing_weights.py` reside at the workspace root to serve as shared cross-layer utilities accessible without creating circular imports. Do not move them into `src/`.

---

## II. Codebase Setup & Verification Protocols

### 1. Hardened System Boot Sequence

Boot order in `main.py` is strictly ordered and must not be changed:

1. **UTF-8 reconfiguration** (Windows stdout/stderr)
2. **Workspace path injection** into `sys.path`
3. **`.env` loading** via `python-dotenv`
4. **LLM server process launch** (`llama-server.exe` as hidden subprocess, GPU-offloaded)
5. **`CortexGraphDB` instantiation** (single shared instance, passed by reference to all consumers)
6. **Background daemon ignition** (`HarvestCoordinator`, `HippocampusDaemon`, `WebWatcherDaemon`)
7. **Cortex Visualizer startup** (FastAPI/Uvicorn on port 8081)
8. **CLI run-loop entry** via `run_interactive_loop(db)`

The `CortexGraphDB` instance is the **single shared source of truth** for the graph. It must be instantiated once in `main.py` and passed by reference wherever needed. Do not create secondary instances.

### 2. Model Configuration

* **Active Model:** `Qwen3.5-9B-Q4_K_M.gguf` (quantized, GGUF format)
* **Multimodal Projector:** `mmproj-Qwen3.5-9B-BF16.gguf` (enables vision capabilities)
* **GPU Offload:** `-ngl 99` (all layers to GPU)
* **Context Window:** `-c 44576` tokens (full context enabled)
* **Server Port:** `8080` (localhost only, `127.0.0.1`)
* **API Compatibility:** OpenAI Chat Completions API (llama.cpp server exposes this natively)

The LLM client (`infrastructure/llm_client.py`) connects to `http://127.0.0.1:8080` using the standard OpenAI Python library with the base URL overridden. The model name is passed as `"local-model"` (ignored by llama.cpp but required by the API schema).

### 3. Cognitive Lock Protocol

All background daemons that invoke the LLM must acquire the cognitive lock before calling the inference server and release it in a `finally` block:

```python
from infrastructure.cognitive_lock import acquire_llm_lock, release_llm_lock
acquire_llm_lock(blocking=True)
try:
    response = client.chat.completions.create(...)
finally:
    release_llm_lock()
```

This prevents multiple threads from simultaneously competing for the LLM, which causes timeouts, context corruption, and degraded response quality. The `CortexWatcher` also checks `is_llm_busy()` before beginning ingestion cycles.

### 4. Automated Vector Storage (CortexDB)

* **Hybrid Store:** `CortexGraphDB` combines a `NetworkX` directed graph (structural memory) with a `ChromaDB` persistent vector store (semantic memory). Both are kept in sync during every ingestion and merge operation.
* **Deduplication:** File identity is verified using `SHA-256` content hashes stored in `cortex_provenance.json`. Files with a matching hash are archived immediately without re-processing.
* **Quarantine Registry:** Files that fail OS-level lock acquisition three or more times are permanently renamed to `.quarantined` and excluded from future processing cycles.
* **Atomic Writes:** All graph saves use an atomic write pattern — data is first written to a `<name>_<uuid>.tmp` file, then `os.replace()` (atomic at OS level) swaps it over the target. This prevents torn commits on crash.
* **Torn Commit Recovery:** On every boot, `CortexGraphDB` scans the `data/proposals/` directory for any files with a `.processing` suffix (indicating an in-flight merge commit that was interrupted). These are automatically rolled back before normal operation resumes.

### 5. Chunk Fragmentation & Knowledge Extraction

* Source text is chunked by `CortexExtractor` before passing to the LLM.
* Each chunk is processed individually to extract subject-predicate-object triplets.
* Chunk text is also stored directly in ChromaDB (as `type: "chunk"`) for raw semantic retrieval.
* Node subjects are separately upserted to ChromaDB (as `type: "node"`) to serve as graph entry-point anchors for semantic queries.

---

## III. The Routing & Processing Pipeline

User input is evaluated across a multi-stage sequential execution stack. The pipeline has been significantly extended since v3.0.

```
[ User Input ]
      │
      ▼
┌──────────────────────────────────┐
│ Stage 1: Language Interceptor    │ → Detects !bang commands:
│ (nlp_parser.process_user_input)  │   !research → spawn background researcher
│                                  │   !forge    → JIT Skill Forge trigger
│                                  │   !run      → DAG workflow launcher
└──────────────────────────────────┘
      │
      ▼
┌──────────────────────────────────┐
│ Stage 2: Intent Router           │ → Rule-based reflex arcs (keyword matching),
│ (intent_router.semantic_route)   │   then learned routing weight bias check,
│                                  │   then LLM-based structured JSON classification.
│                                  │   Outputs: intent + vibe + confidence + reason
└──────────────────────────────────┘
      │                 │
      │ (simple chat)   │ (tool-requiring intents)
      ▼                 ▼
[ chat_with_bot ]  [ OrchestratorFacade.process_turn() ]
                         │
                         │  Multi-step agentic loop (max 5 iterations):
                         │  LLM → tool_call → validate (Pydantic) → execute → repeat
                         │
              ┌──────────┼──────────┬──────────┐
              ▼          ▼          ▼          ▼
         [query_cortex][run_python][web_search][run_skill/
          CortexGraphDB  Python     WebEngine  traverse_graph]
                         Sandbox               Skills Library
              │
              ▼
[ Synthesis Context Injection ]
  Tool results fed back to LLM → final streamed answer to user
```

### Stage 1: Language Interceptor (`nlp_parser.py`)

All incoming messages pass sequentially through `process_user_input`. The interceptor recognises three hard-wired triggers:

| Command Prefix | Action | Internal Signal |
|---|---|---|
| `!research <topic>` | Spawns deep background researcher | `__SPAWN_RESEARCHER__\|<topic>` |
| `!forge <description>` | JIT Skill Forge (on-demand tool creation) | `__SPAWN_FORGE__\|<description>` |
| `!run <dag_name>` | Executes a named DAG workflow | `__EXECUTE_DAG__\|<dag_name>` |

All other input passes through unchanged (legacy aggressive domain-regex overrides have been removed).

### Stage 2: Intent Analysis & Routing Weights

The Intent Router classifies every input into exactly one of these intents:

| Intent | Description |
|---|---|
| `casual_chat` | Conversational response; no tool execution |
| `web_search` | Live internet data retrieval |
| `query_cortex` | Semantic search of local knowledge graph |
| `traverse_graph` | Multi-hop graph relationship traversal |
| `run_python` | Code generation and sandboxed execution |
| `execute_dag` | Multi-step predefined workflow |
| `deep_think` | Complex multi-tool reasoning chain |
| `memory_recall` | Short-term working memory retrieval |
| `system_command` | Direct system command (`/skills`, `/ingest`, etc.) |
| `ask_clarification` | Ambiguous input — request more detail |

Classification priority order:
1. **Hard-coded reflex arcs** (rule-based keyword matching — fastest path, no LLM needed)
2. **Routing weight bias check** (if a learned weight ≥ 0.92 with ≥ 3 evidence events, hard-override)
3. **Soft routing hint injection** (if weight 0.72–0.92, inject hint into LLM prompt)
4. **LLM structured classification** (JSON response via `response_format: json_object`)

Manual correction commands (`!cortex`, `!search`) still function and trigger routing weight reinforcement. All routing events are appended to `routing_events.jsonl` and periodically decayed by the `DreamMonitor`.

### Stage 3: Orchestrator Agentic Loop (`orchestrator.py`)

For all tool-requiring intents, `OrchestratorFacade.process_turn()` executes a multi-step agentic loop:

* **Pydantic Gateway:** Every tool call produced by the LLM is validated against typed schemas before execution (`RunPythonArgs`, `QueryCortexArgs`, `WebSearchArgs`, `RunSkillArgs`, `TraverseGraphArgs`). Malformed tool calls are bounced back to the LLM with a correction prompt.
* **Anti-Paralysis Guard:** If the Cortex returns "Cortex Graph is empty" or "no relationships exist", the orchestrator immediately halts the tool loop and synthesises a response. The LLM is forbidden from re-querying the same tool.
* **Reasoning Strip:** `<think>...</think>` blocks from the LLM response are stripped before tool arguments are parsed, preventing reasoning tokens from corrupting JSON payloads.
* **Working Memory:** The last 10 conversation turns are maintained in `self.working_memory` and injected into every orchestration payload.
* **Skill Forge Telemetry Hook:** On successful Python sandbox execution (exit code 0), the task description and generated code are appended to `data/sandbox_history.jsonl` for Skill Forge analysis.

---

## IV. Background Daemon Suite

The following daemons launch at boot and run continuously in daemon threads.

### Boot-Time Daemons (started in `main.py`)

| Daemon | Class | Interval | Responsibility |
|---|---|---|---|
| Harvest Coordinator | `HarvestCoordinator` | Every 4 hours | Entity resolution proposals + Curiosity-driven web harvesting |
| Hippocampus | `HippocampusDaemon` | Every 12 hours | Transcript consolidation into Core Memory files |
| Web Watcher | `WebWatcherDaemon` | Every 6 hours | Proactive breaking-news scan of top Cortex topics |

### Orchestrator-Spawned Daemons (started in `OrchestratorFacade.__init__`)

| Daemon | Class | Trigger | Responsibility |
|---|---|---|---|
| Cortex Watcher | `CortexWatcher` | Every 3600 seconds | Hourly dropzone polling; respects cognitive lock |
| Dream Monitor | `DreamMonitor` | 10 min idle + hardware safe | Self-reflection, AutoCoder, Skill Forge, Predictive Engine |

### Dream Mode Maintenance Sequence

When `DreamMonitor` triggers (hardware-safe idle), it executes in strict order:

1. **Self-Reflection Cycle** — Reviews `episodic_ledger.json`, generates a corrective must-remember triplet via LLM, appends it to the ledger. Deduplication guard prevents duplicate entries.
2. **AutoCoder Cycle** — Scans skills manifest for `failure_count > 0`. Runs Actor-Critic repair loop (up to 3 attempts with Neuromodulation temperature adjustment). Circuit breaker drops a quarantine report on total failure.
3. **Skill Forge Cycle** — Reads `sandbox_history.jsonl`. If ≥ 3 repetitions of a task pattern are detected, the LLM abstracts a permanent skill, validates it through AST scan + sandbox dry-run, and saves to `skills_library/`.
4. **Predictive Engine** — Fires only between 04:00–12:00 local time and only once per calendar day. Executes `morning_brief` DAG and drops the output into `data/cortex_dropzone/`.

**Hardware Governor:** Dream Mode aborts if CPU > 85%, RAM > 90%, GPU VRAM > 85%, or GPU temperature > 80°C.

---

## V. Knowledge Pipeline: Ingestion Architecture

The ingestion pipeline is multi-stage and runs across two subsystems.

### Passive Ingestion (CortexWatcher → CortexDB)

1. `CortexWatcher` polls `data/cortex_dropzone/` every 3600 seconds.
2. Checks `is_llm_busy()` (cognitive lock) before proceeding.
3. For each `.txt` or `.md` file: SHA-256 hash check → chunking → LLM triplet extraction (with cognitive lock) → NetworkX graph mutation (locked) → ChromaDB upsert (unlocked) → auto-tagging → weight seeding → provenance record update → archive.

### Pre-Ingestion Pipeline (HarvestCoordinator)

The Harvest Coordinator implements a **Two-Phase Commit** protocol for entity resolution:

1. **Phase 1 (Dry Run):** `EntityResolutionPipeline` generates a merge proposal JSON saved as `.pending`.
2. **Phase 2 (Apply):** File is renamed to `.processing` (torn-commit target). Merges are applied to the graph. File is moved to `archive/`.
3. **HITL Quarantine:** Merges with confidence 0.70–0.95 are isolated in `proposals/quarantine/` for human review rather than auto-applied.
4. **Rollback:** If a `.processing` file is detected on boot, `revert_proposal()` undoes all edges and nodes associated with that transaction ID.
5. **Curiosity Harvesting:** After entity resolution, the coordinator identifies "fringe nodes" (degree = 1, connected to a core node with degree > 3), performs silent web searches for them, runs the Epistemological Filter (zero-trust LLM extraction), and drops verified triplets into the dropzone.

### Memory Consolidation (HippocampusDaemon)

Every 12 hours, `HippocampusDaemon` scans `data/cortex_archive/` for unconsolidated raw transcripts, sends them to the LLM for long-term preference and constraint extraction, and drops a `core_memory_consolidation_<timestamp>.md` file into the dropzone for re-ingestion. Processed transcripts are moved to `data/cortex_archive/consolidated/`.

---

## VI. Skill System Architecture

### The Zero-Trust Skill Pipeline

Every skill — whether created by the Skill Forge, the AutoCoder, or a human — passes through the same validation gate before being saved or executed:

**Gate 1 — AST Static Analysis (`_validate_skill_code`):**
Rejects code containing:
- Dangerous imports: `os`, `sys`, `subprocess`, `shutil`, `socket`, `ctypes`, `multiprocessing`, `requests`, `urllib`, `httpx`, `http`, `threading`, `asyncio`, `builtins`, `importlib`, `pathlib`, `pickle`
- Dangerous calls: `eval()`, `exec()`, `compile()`, `__import__()`, `open()`
- Interpreter introspection: `__globals__`, `__closure__`, `__code__`, `__subclasses__`, `__builtins__`, `globals()`, `locals()`
- Reflective access via `getattr()` to any dangerous name

**Gate 2 — Sandbox Dry Run:**
The code is wrapped with a JSON-serializable argument injector and executed as an isolated subprocess from `sandbox/`. Exit code must be 0. Timeout: 8 seconds (save), 10 seconds (execution).

**Gate 3 — Atomic Write:**
On passing both gates, the skill code and YAML manifest are written atomically using `os.replace()`.

### Skill Manifest Schema (YAML)

Each skill in `skills_library/` must have a paired `.yaml` manifest:
```yaml
name: skill_name
filename: skill_name.py
description: "Short human-readable description"
created_at: "2026-06-05T..."
last_updated: "2026-06-05T..."
success_count: 0
failure_count: 0
last_error: ""
hash: "<sha256 of code>"
```

The manifest is the authoritative source of skill health metrics for the AutoCoder.

---

## VII. Operational Maintenance & Protection Rules

* **Atomic Writes Everywhere:** All state files (graph, manifest, skill code, provenance, ledger) use the write-to-temp-then-replace pattern. Never write directly to the target file.
* **Cognitive Lock Discipline:** Any background thread that calls the LLM must use `acquire_llm_lock(blocking=True)` / `release_llm_lock()` with a `finally` guard. Violation causes unpredictable LLM corruption.
* **Quarantine Over Crash:** When a file, skill, or merge proposal repeatedly fails, quarantine it (rename, move, flag) rather than retrying indefinitely. Circuit breakers are mandatory.
* **No Hardcoded Secrets:** All API keys must remain in `.env`, protected by `.gitignore`. Infrastructure clients must read from `os.environ`.
* **Domain Layer Purity:** `src/domain/` must never import from `src/infrastructure/`. Pass clients and DB instances via constructor injection.
* **Root Module Stability:** Do not refactor `skill_factory.py`, `routing_weights.py`, or `skill_context.py` into `src/` subdirectories. They are cross-layer shared utilities and moving them breaks all existing relative import chains.
* **TTL Cleanup:** The `data/proposals/archive/` directory enforces a 30-day TTL. Files older than 30 days are deleted automatically by the HarvestCoordinator on each cycle.
* **Visualizer Safety:** The Cortex Visualizer (port 8081) exposes graph data read-only over HTTP. It must never expose write endpoints.
