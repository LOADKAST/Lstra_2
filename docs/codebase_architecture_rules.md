# Astra_2 Codebase & Directory Architecture Rules

This document outlines the strict organizational design, directory tracking rules, component layers, and workflow execution protocols for the Astra_2 framework. All future modifications, modules, and skills must strictly comply with these structural mandates.

---

## I. Directory Architecture & Layer Map

Astra_2 utilizes a highly decoupled, strict **Onion Architecture** designed to isolate core business rules from infrastructure mechanisms and presentation clients.

```
Astra_2/
├── .gitignore              → Excludes secrets, local models, VENV, and data cache
├── .env                    → Environment variables and external API keys
├── main.py                 → System bootstrap; instantiates local LLM server
├── app.py                  → Web UI interface layer (Chainlit execution context)
├── data/                   → Authoritative state storage directory
│   ├── logs/               → Automated routing event archives
│   ├── cortex_store/       → ChromaDB vector binaries
│   ├── dag_templates.json  → Validated multi-step workflow blueprints
│   ├── episodic_ledger.json→ Compacted semantic long-term memory
│   └── routing_weights.json→ Self-correcting phrase-intent weight matrix
├── skills_library/         → Modular, sandboxed skill configurations
│   ├── *.py                → Isolated algorithmic code execution blocks
│   └── *.yaml              → Explicit auto-discovery parameter manifests
├── tests/                  → Verification suite for routing and logic guards
└── src/                    → Core system source code
    ├── domain/             → Pure business rules, entities, and data models
    ├── application/        → Service orchestrators, daemons, and DAG engines
    ├── infrastructure/     → Concrete external clients, databases, and servers
    ├── engines/            → Specialized logical processing sub-systems
    └── presentation/       → User interfaces, CLI run-loops, and input parsers
```

### Dependency Rules (The Architectural Ring)

* **Inward Flow Only:** Outer layers may import from inner layers, but inner layers **must never** import from outer layers.
* **Domain Isolation:** Code residing in `src/domain/` must remain completely pure and isolated from database, file-system, or LLM-client implementations.
* **Dependency Injection:** To bridge boundaries, pass structural objects (such as the LLM client or database interfaces) downward into the domain layer as execution arguments via dependency injection.

---

## II. Codebase Setup & Verification Protocols

### 1. Hardened System Boot

* **Inference Initialization:** Execution begins at `main.py`, which is responsible for configuring the explicit workspace environment variables and verifying background server execution.
* **Server Offloading:** The native local inference server executes as a hidden system process, fully offloading model weights and multi-modal project structures directly to the GPU using explicit layer context caps.

### 2. Automated Vector Storage (CortexDB)

* **Directory Ingestion:** On startup, the vector engine dynamically crawls and absorbs documents dropped into local dropzones.
* **Triple-Check Deduplication:** File changes are verified through a sequential timestamp, sizing, and cryptographically sound SHA-256 content-hash verification routing before triggering updates.
* **Chunk Fragmentation:** Source text file data must be processed using overlapping windows optimized to preserve textual boundaries, preventing fractured lines from degrading semantic retrieval precision.

---

## III. The Routing & Processing Pipeline

User input is evaluated across a multi-stage sequential execution stack before the primary local reasoning language engine is granted execution privileges:

```
[ User Input ]
      │
      ▼
┌───────────────────────────────┐
│ Stage 1: Presentation Layer   │ → Intercepts hard global meta-prompts, personal
│ (nlp_parser.process_input)    │   domains, and real-time knowledge triggers.
└───────────────────────────────┘
      │
      ▼
┌───────────────────────────────┐
│ Stage 2: Application Layer    │ → Dynamically analyzes semantic confidence, extracts
│ (intent_router.semantic_route)│   DAG/workflow parameters, and computes telemetry.
└───────────────────────────────┘
      │
      ▼
┌───────────────────────────────┐
│ Stage 3: Operational Layer    │ → Executes isolated Python code block sandboxes, 
│ (Skill Library / DAG Executor)│   Cortex DB queries, or external data feeds.
└───────────────────────────────┘
      │
      ▼
[ Synthesis Context Injection ] ───→ Feeds distilled facts into Qwen's 4K thinking buffer.
```

### 1. Stage 1: Natural Language Interception

* All incoming messages must pass sequentially through `process_user_input`.
* High-priority personal matching hooks (e.g., `"astrology"`, `"journal"`) act as strict bypass lists, immediately appending a forced execution flag (`!cortex`) to steer the query directly to local storage before web search routers attempt extraction.

### 2. Stage 2: Intent Analysis & Telemetry Matrix

* Telemetry metrics must be recorded using structured formatting to easily track query execution history.
* If manual system correction commands are received (e.g., `!search`, `!cortex`), the system maps the phrase to its target operational execution vector, triggers positive or negative feedback weights, and commits reinforcement parameters to `routing_weights.json`.

### 3. Stage 3: Workflow Chaining & Skills Manifests

* **Dynamic DAG Architecture:** When executing multi-step pipelines via `execute_dag`, configurations must follow structural guidelines defined in the template files. Variable outcomes can be seamlessly piped downward using double-bracket format sequences (e.g., `{{step_name.output}}`).
* **Modular Tool Expansion:** The system features standalone tools that execute in sandboxed Python blocks. New capabilities must be explicitly declared inside modular folder structures, defining both structural properties and functional parameters to be automatically mapped to execution loops.

---

## IV. Operational Maintenance & Protection Rules

* **Log Rotation Constraints:** To keep runtime performance crisp and prevent background data threads from oversaturating working memory, log files must be actively monitored. The moment storage limits are breached, files are moved to dedicated directories under timestamp labels, refreshing active operational files.
* **Memory Purification Loops:** Long-term episodic records are automatically evaluated. Redundant context fragments or architectural loops are compressed through specialized scripts into distilled, single authoritative entries via local language model reasoning.
* **Schema Fault Tolerances:** State management features validation logic. If database config records suffer structural damage or parsing errors, the framework completely recovers by rewriting a fresh set of default parameters, protecting execution channels from crashing mid-cycle.
