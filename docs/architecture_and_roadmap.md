# Astra_2 Framework: Architecture & Future Upgrade Roadmap

**Version:** 3.0 (Decoupled Onion Architecture)
**Last Updated:** May 2026

## 1. Current Architectural State (The Baseline)

Before implementing future upgrades, any developer must understand the current production baseline. Astra_2 is a local, autonomous, multi-agent framework built on a strict "Onion Architecture."

* **The Brain (Inference):** Powered by a local reasoning model (default: `Qwen3.5-9B` with `mmproj`). The token guillotine is disabled, providing a massive 4,000-token headroom for heavy Retrieval-Augmented Generation (RAG) and complex reasoning tasks.
* **The Router (Nervous System):** A deterministic Natural Language Processing (NLP) interceptor (`nlp_parser.py`) sits in front of the LLM. It routes specific domains (e.g., "astrology", "news", "stocks") directly to tools, saving LLM compute and enforcing 100% reliability.
* **The Memory (Self-Healing):** A dual-layer system. Short-term context is handled by a sliding window. Long-term context is stored in an Episodic Ledger (`episodic_ledger.json`). A background `DreamMonitor` daemon periodically runs a semantic compaction protocol to cluster and deduplicate redundant memories using the LLM.
* **The Hands (Skills Library):** Tools are heavily sandboxed and strictly defined by per-skill `.yaml` manifests. The system auto-discovers new skills dropped into the `skills_library/` directory.
* **The Orchestrator:** The `DynamicDAGExecutor` enables multi-step, autonomous workflows using a "Template-First" approach. It resolves variables across steps (e.g., passing web search results into a Python script) while trapping execution errors gracefully.

---

## 2. Phase 2 Upgrade Roadmap: The Frontiers

The infrastructure is now stable, self-cleaning, and modular. Future development should focus on expanding capability across these three primary frontiers.

### Initiative A: Real-World Automation (The Executive Assistant)

**Objective:** Connect Astra_2's localized brain to external personal data streams.
**Technical Implementation Plan:**

1. **OAuth Integration:** Establish a secure token manager inside `infrastructure/` to handle Google/Microsoft OAuth flows without exposing credentials.
2. **Calendar & Email Skills:** Build `read_emails.yaml`/`.py` and `manage_calendar.yaml`/`.py` in the `skills_library`.
3. **Morning Brief DAG:** Create a new template in `dag_templates.json` that triggers automatically at a specific time:
* *Step 1:* Fetch unread high-priority emails.
* *Step 2:* Fetch today's calendar events.
* *Step 3:* Synthesize a Markdown daily briefing.

### Initiative B: Multimodal Expansion (Vision & UI)

**Objective:** Leverage the existing `mmproj` (Multimodal Projector) model weights to give the agent "sight."
**Technical Implementation Plan:**

1. **UI Upgrade:** Update `app.py` (Chainlit interface) to accept image and file attachments.
2. **Parser Update:** Modify `nlp_parser.py` and `intent_router.py` to detect when a base64 image string is present in the user payload.
3. **Vision LLM Call:** Update `llm_client.py` to format the API request to the `llama.cpp` server using the standard OpenAI Vision API schema (passing the image URL as a data string).
4. **Use Cases:** Code generation from UI mockups, chart analysis, and visual web scraping.

### Initiative C: Swarm Architecture (Multi-Agent Routing)

**Objective:** Optimize speed and VRAM by decoupling from a single LLM and using specialized models for different tasks.
**Technical Implementation Plan:**

1. **Multi-Server Deployment:** Modify `main.py` to boot multiple instances of `llama-server` on different ports (e.g., Port 8080: `Qwen3.5-9B` for heavy logic; Port 8081: `Llama-3-8B` for fast casual chat).
2. **Router Matrix Upgrade:** Update `intent_router.py` to route prompts to the appropriate port based on the classified intent.
* *Example:* `casual_chat` goes to the lightweight model. `execute_dag` or `financial_auditor` goes to the heavy reasoning model.
3. **Agent Handoffs:** Allow skills to explicitly request a specific model tier in their `.yaml` manifest.

---

## 3. Developer Guidelines: How to Extend the Framework

### Adding a New Skill

To give Astra_2 a new capability, you do not need to edit the core architecture.

1. Create a Python execution file (e.g., `skills_library/my_new_tool.py`).
2. Create a sibling YAML manifest (e.g., `skills_library/my_new_tool.yaml`) defining the `name`, `description`, and required `parameters`.
3. The `skill_factory.py` will auto-discover the tool on the next boot, and the `intent_router.py` will immediately know how to use it.

### Adding a New Workflow (DAG)

To create a complex, multi-step agent behavior:

1. Open `data/dag_templates.json`.
2. Add a new JSON object defining the steps, the skills to call, and the variable routing (using `{{step_name.output}}` syntax).
3. The agent can now be commanded to execute this workflow dynamically.

### Infrastructure Safety Rules

* **No Hardcoded Secrets:** All API keys must remain in the `.env` file, protected by the `.gitignore`.
* **Strict Imports:** Domain logic (`src/domain/`) must never import Infrastructure logic (`src/infrastructure/`). Use Dependency Injection (passing the client as an argument) to bridge layers.
* **Test-Driven NLP:** If you add a new heuristic to `nlp_parser.py`, you **must** add a corresponding assertion test to `tests/test_nlp_parser.py`.
