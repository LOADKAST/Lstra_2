# Document 3 — Component Descriptions
## A Plain-English Map of Every Part of Astra

---

## How to Read This Document

Each component is described by:
- **What it does** (its job)
- **Runs in** Foreground (while you're actively using Astra) or Background (silently, all the time)
- **Reads from** (what inputs it depends on)
- **Writes to** (what it produces or changes)
- **Talks to** (which other components it directly interacts with)
- **If it fails** (what happens when this component has a problem)

---

## Component 1: The Language Interceptor

**What it does:**
The very first layer of Astra. Every single thing you type passes through here before anything else. It looks for special "bang commands" — shorthand trigger words that start with `!` — and turns them into instructions for the rest of the system. It also performs simple text cleanup (stripping extra spaces, normalizing input).

**Runs in:** Foreground

**Reads from:** Raw text that you type into the interface

**Writes to:** A cleaned or rewritten version of your message; system log entries

**Talks to:** The Intent Router (passes normal messages); the background task launcher (spawns research, forge, or workflow jobs)

**Special triggers it recognises:**
- `!research <topic>` → Spawns a deep background research task
- `!forge <description>` → Immediately creates a new skill on demand
- `!run <workflow>` → Launches a predefined multi-step automated workflow

**If it fails:** The message is passed through unchanged, and Astra falls back to normal chat mode. No crash.

---

## Component 2: The Intent Router

**What it does:**
The decision-maker. After the interceptor, every message arrives here. The router decides *what type of action* the user wants. It classifies the message into one of ten fixed intent categories, assigns a confidence score, and picks a response mode accordingly.

It works in two modes:
1. **Rule-based mode:** Fast keyword matching. Phrases like "search the web" or "read my files" are detected in milliseconds, before the AI model is even consulted.
2. **AI-based mode:** For ambiguous inputs, the local AI model is asked to make a classification decision in a structured format (JSON). This is more reliable for complex or unusual phrasing.

A third mechanism is the **learned routing weights** — a record of which tool types have historically been confirmed correct for specific phrases in this user's personal usage. Over time, high-confidence patterns from this registry can override the AI model entirely, making routing faster.

**Runs in:** Foreground

**Reads from:** Your processed message; the routing weights file; the list of currently available custom skills; the AI model (for ambiguous cases)

**Writes to:** A routing decision (intent + confidence + reasoning notes); routing event logs (for learning)

**Talks to:** The Orchestrator (for tool-requiring intents); the Chat Synthesiser (for simple chat intents); System Commands Handler (for direct commands)

**If it fails:** Defaults to `casual_chat` mode. Astra will attempt to have a normal conversation rather than crashing.

---

## Component 3: The Orchestrator

**What it does:**
The brain that manages complex, multi-step requests. When the Intent Router determines that a request requires using tools, the Orchestrator takes over. It manages a back-and-forth loop with the local AI model:

- "Here is the user's question and the tools available to you. What do you want to do?"
- The AI model requests a tool. The Orchestrator runs it.
- "Here is what the tool returned. Do you have enough to answer now?"
- Repeat until the AI model is satisfied or the loop limit is reached.

The Orchestrator also maintains **working memory** — a rolling list of the last few conversation turns — so that Astra can refer back to what was said earlier in a session.

**Runs in:** Foreground

**Reads from:** The intent decision from the router; the current user message; working memory; the AI model; tool results

**Writes to:** The final streamed response to you; working memory updates; sandbox execution telemetry logs (for Skill Forge to learn from later)

**Talks to:** The AI model (via the local inference server); all tool systems (Cortex, Python sandbox, web engine, skills system); the Skill Forge (via telemetry logs)

**If it fails:** Emits a system log error and stops the current turn. Working memory is preserved. The next message starts fresh.

---

## Component 4: The Cortex (Long-Term Memory System)

**What it does:**
Astra's permanent memory. It has two internal stores that work together:

**The Knowledge Graph:**
A web of connected facts. When Astra reads a document, it extracts "triplets" — subject, relationship, object — and adds them as nodes and edges in the graph.
- Example from a document about investing: `"Warren Buffett"` → `"is known for"` → `"value investing"`
- When you later ask "Tell me about Warren Buffett," the Cortex walks the graph from that node, finds connected facts, and returns them.

**The Vector Store (Semantic Index):**
A mathematical index that lets Astra find passages whose *meaning* is close to your question, even if the exact words don't match. Every document chunk gets converted into a vector representation and stored. Queries are converted into vectors too, and the nearest matches are retrieved.

Both systems are queried simultaneously and their results are merged for the most complete answer.

The Cortex also maintains a **source tags catalogue** — a record of every document that has been ingested, with its topic tags and a short summary. This allows Astra to do quick "What documents do you have on X?" lookups without searching the full graph.

**Runs in:** Both — actively queried in foreground; ingestion happens in background via the Cortex Watcher

**Reads from:** Documents dropped into the knowledge drop folder; query requests from the Orchestrator

**Writes to:** The knowledge graph file (updated continuously); the vector store database; the source tags catalogue; the document archive (processed files are moved here)

**Talks to:** The Cortex Watcher (which feeds it documents); the Orchestrator (which queries it); the Knowledge Extractor (which parses documents into triplets)

**If it fails:** If the vector store fails to start, Astra falls back to graph-only mode. If the graph is empty, it returns a clear "Cortex is empty" message rather than crashing.

---

## Component 5: The Knowledge Extractor

**What it does:**
The part of the Cortex that reads raw text and turns it into structured knowledge. When a new document is ingested, the Extractor:
1. Splits the text into manageable chunks.
2. Sends each chunk to the local AI model with an instruction to extract subject-predicate-object triplets.
3. Returns the extracted triplets for storage in the knowledge graph.

The Extractor uses a **cognitive lock** to coordinate with the Orchestrator — it will not use the AI model at the same time as a user request, preventing response delays or conflicts.

**Runs in:** Background (during ingestion, triggered by the Cortex Watcher)

**Reads from:** Raw text from documents in the drop folder; the AI model (to extract triplets)

**Writes to:** Triplets sent to the Cortex for graph insertion

**Talks to:** The Cortex; the AI model via the cognitive lock

**If it fails:** The failing document is moved to an error folder. The rest of ingestion continues. Repeated failures quarantine the file permanently.

---

## Component 6: The Cortex Watcher

**What it does:**
A silent background watchman. It polls the document drop folder once every hour. When it finds new `.txt` or `.md` files that haven't been processed yet, it hands them off to the Knowledge Extractor for ingestion into the Cortex.

It also checks the cognitive lock before starting ingestion — if the AI model is currently being used for a user conversation, the watcher waits until the model is free before processing new files.

**Runs in:** Background (daemon thread, always active)

**Reads from:** The document drop folder (looks for new files)

**Writes to:** Nothing directly — it triggers the Cortex ingestion pipeline

**Talks to:** The Knowledge Extractor / Cortex ingestion system; the cognitive lock

**If it fails:** Logs the error and waits for the next poll cycle. No documents are lost — they remain in the drop folder for the next attempt.

---

## Component 7: The Python Sandbox

**What it does:**
Astra's code execution environment. When the Orchestrator needs to run a script, the Sandbox:
1. Runs a **static code scan** (AST analysis) to block dangerous patterns before execution.
2. Writes the code to a uniquely-named temporary file.
3. Runs that file as a completely separate, isolated child process.
4. Captures the output.
5. Cleans up the temporary file.
6. Returns the captured output to the Orchestrator.

The sandbox enforces **hard resource limits**: a 10-second execution timeout, and complete separation from the main Astra process (the script cannot access Astra's memory or state directly).

**Runs in:** Foreground (triggered by Orchestrator tool calls)

**Reads from:** Python code generated by the AI model; execution arguments from the Orchestrator

**Writes to:** Execution output (returned to Orchestrator); telemetry logs (for the Skill Forge to learn from)

**Talks to:** The Orchestrator; the Static Code Validator; the Skills Library (when running registered skills vs. one-off scripts)

**If it fails:** Returns an error message including the exit code, standard output, and error output. The Orchestrator feeds this error back to the AI model, which may generate corrected code for a retry.

---

## Component 8: The Skills Library

**What it does:**
A permanent, organised registry of reusable Python tools that Astra has built and tested. Think of it as Astra's personal toolbox. Every skill has:
- A name
- A description
- The Python code (with a standard entry point function)
- A creation date and last-updated timestamp
- A success counter and a failure counter
- A record of the last error (if any)

Skills are called by name. When a skill is called, the Skill Library looks up the code, validates it is still intact, and sends it to the Python Sandbox for execution.

**Runs in:** Foreground (when skills are called); Background (Auto-Coder modifies this during repair cycles)

**Reads from:** The skills manifest (metadata); the skills code files

**Writes to:** Skills manifests (updated after each execution to track success/failure); skills code files (when Auto-Coder repairs a broken skill)

**Talks to:** The Orchestrator (which calls skills); the Auto-Coder (which repairs broken ones); the Skill Forge (which creates new ones)

**If it fails:** Returns a descriptive error string. The failure counter for the affected skill is incremented so the Auto-Coder can prioritise it for repair.

---

## Component 9: The Skill Forge

**What it does:**
Astra's self-learning engine. It analyses the log of every script that Astra has run in the Python Sandbox. When it detects that the same *type of task* has been solved three or more times using throwaway scripts, it:
1. Extracts the pattern.
2. Asks the AI model to write a clean, general-purpose version of that solution.
3. Puts the result through the static code validator and a test run.
4. If it passes, saves it to the Skills Library as a permanent named skill.

There are two modes:
- **Passive Forge (Tier 2):** Runs automatically during Dream Mode, analysing accumulated history without user involvement.
- **Active Forge (Tier 1 / JIT):** Triggered immediately when you use `!forge <description>`, creating a custom skill on demand in real time.

**Runs in:** Background (during Dream Mode for passive); Foreground (for active `!forge` commands)

**Reads from:** The sandbox execution history log; the AI model

**Writes to:** New skills in the Skills Library; the Cortex Watcher drop folder (results of active forge are announced back to the user via a message queue)

**Talks to:** The Skills Library; the Python Sandbox (for dry-run validation); the AI model

**If it fails:** Logs the failure. Nothing is saved. The system continues normally.

---

## Component 10: The Auto-Coder (Self-Repair)

**What it does:**
Astra's self-repair mechanism. During Dream Mode, it scans the skills manifest for any skill with a failure count greater than zero. It selects the most broken skill, reads its source code and error history, and enters a **repair loop** using an Actor-Critic design:

- **The Actor:** The AI model generates a fixed version of the code.
- **The Critic:** The sandbox tests the fix. If exit code is 0, the fix is accepted. If not, the error is fed back to the Actor for another attempt.
- Up to 3 attempts are made.
- If all attempts fail, the skill is **quarantined**: a report is generated describing the failure, and the skill is flagged for human review.

The Auto-Coder also uses **neuromodulation**: a smart system that adjusts how "creative" or "precise" the AI model's fix attempts are, based on the type of error being repaired.

**Runs in:** Background (during Dream Mode)

**Reads from:** Skills manifest (to find broken skills); skill source code files; error logs; the AI model

**Writes to:** Repaired skill code files; updated manifest entries (resetting failure counters on success); quarantine reports in the Cortex drop folder

**Talks to:** The Skills Library; the Python Sandbox; the AI model

**If it fails:** The skill remains broken. A circuit breaker note is dropped into the knowledge system. The Auto-Coder moves on.

---

## Component 11: The Dream Monitor

**What it does:**
The supervisor of all background activity. It watches two things:
1. **Your activity:** If you have not typed anything for 10 minutes, the system is considered idle.
2. **Hardware health:** It checks CPU load, RAM usage, GPU utilisation, and GPU temperature.

Only when both conditions are met — idle *and* hardware is safe — does it trigger the background maintenance sequence: self-reflection, auto-correction, skill forging, and predictive pre-caching.

Each Dream Mode cycle only runs once per idle block, preventing duplicate processing.

**Runs in:** Background (always, as a daemon thread)

**Reads from:** The activity timer; system hardware metrics (CPU, RAM, GPU); the ledger of recent behaviour records

**Writes to:** The episodic ledger (self-reflection entries); routing weight adjustments

**Talks to:** The Auto-Coder; the Skill Forge; the Predictive Engine; the routing weights system

**If it fails:** Dream Mode is skipped for that idle period. The next idle period tries again. User experience is not affected.

---

## Component 12: The Predictive Engine

**What it does:**
A chronological pre-caching system. It fires once per day, between 4 AM and noon, during idle time. It automatically runs the "Morning Brief" workflow, which collects news, market data, and other time-sensitive information, and drops the output into the Cortex drop folder as a ready-to-read document.

This means that when you sit down at your computer in the morning and ask "What's happening today?", Astra can answer instantly from already-cached knowledge, rather than making you wait.

**Runs in:** Background (during Dream Mode, chronologically gated)

**Reads from:** Workflow templates; the AI model; live web data (via the web engine); a state file that records whether today's pre-cache has already been done

**Writes to:** Pre-cached report documents in the Cortex drop folder

**Talks to:** The workflow execution engine; the Cortex Watcher (which picks up the generated report for ingestion)

**If it fails:** Logs the error. No pre-cached content is available for the morning, but Astra can still do a live search when asked.

---

## Component 13: The Web Engine

**What it does:**
Handles all live internet queries. When the Orchestrator needs web data, it calls the Web Engine with a search query. The engine searches the internet, retrieves the results, filters for relevant content, and returns a formatted summary.

The Web Engine maintains a **persistent connection pool** — rather than opening and closing a new connection for every search, it keeps connections ready, which speeds up repeated web lookups.

**Runs in:** Foreground (triggered on demand by the Orchestrator)

**Reads from:** Search queries from the Orchestrator; live internet data

**Writes to:** Formatted search results returned to the Orchestrator

**Talks to:** The Orchestrator

**If it fails:** Returns a "no grounded results" message. The Orchestrator notifies the AI model, which can either try rephrasing the search or tell the user the data was unavailable.

---

## Component 14: The DAG Workflow Executor

**What it does:**
Runs complex, predefined multi-step workflows. A **DAG** (Directed Acyclic Graph) is a workflow blueprint — a map of tasks that must be done in a specific order, where each step's output feeds into the next.

Examples of workflows:
- "Morning Brief": Fetch news → Fetch market data → Summarise everything → Write a report
- "Financial Audit": Look up portfolio data → Run calculations → Generate a structured summary

The executor reads a workflow template, runs each step in order, collects all outputs, and assembles a final report.

**Runs in:** Foreground (when invoked); Background (by the Predictive Engine during pre-caching)

**Reads from:** Workflow template files; results from sub-tools (web engine, Python sandbox, Cortex)

**Writes to:** Final workflow output (returned to the Orchestrator or the Predictive Engine)

**Talks to:** The Orchestrator; the Web Engine; the Python Sandbox; the Cortex

**If it fails:** Returns a partial result with an error note. Individual step failures do not stop the entire workflow unless that step is required for subsequent steps.

---

## Background vs. Foreground: Quick Reference

| Component | Mode |
|---|---|
| Language Interceptor | Foreground |
| Intent Router | Foreground |
| Orchestrator | Foreground |
| Python Sandbox | Foreground |
| Web Engine | Foreground |
| DAG Workflow Executor | Foreground / Background |
| Cortex (query side) | Foreground |
| Cortex (ingestion side) | Background |
| Knowledge Extractor | Background |
| Cortex Watcher | Background |
| Dream Monitor | Background |
| Auto-Coder | Background |
| Skill Forge | Background / Foreground (for `!forge`) |
| Predictive Engine | Background |

---

*Previous: [Document 2 — Architecture Overview](./02_Architecture_Overview.md)*
*Next: [Document 4 — User Manual](./04_User_Manual.md)*
