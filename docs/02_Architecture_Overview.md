# Document 2 — Architecture Overview
## How Astra Works Internally

---

## Overview

Astra is built as a set of **layered, cooperating systems** — each one with a clear job, and each one designed to keep working even if another part has a problem. The diagram below describes how information flows through the system, from the moment you type something until Astra responds.

```
┌─────────────────────────────────────────────────────────┐
│                        YOU                             │
│               (Type a message or command)              │
└─────────────────────────┬───────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────┐
│                  LANGUAGE INTERCEPTOR                   │
│       Reads raw input, detects special commands,        │
│       rewrites or passes the message downstream         │
└─────────────────────────┬───────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────┐
│                 INTENT ROUTER (The Sorter)              │
│  Classifies what the user wants (chat? web? code?       │
│  memory? workflow?) and assigns a confidence score.     │
│  Uses both rule-based logic and the local AI model.     │
└──────────┬──────────────┬──────────────┬────────────────┘
           │              │              │
           ▼              ▼              ▼
     [Casual Chat]  [Tool Dispatch]  [System Command]
           │              │              │
           │              ▼              │
           │   ┌───────────────────┐    │
           │   │  ORCHESTRATOR     │    │
           │   │  (The Brain)      │    │
           │   │  Runs a multi-step│    │
           │   │  tool loop using  │    │
           │   │  the local AI     │    │
           │   └─────────┬─────────┘    │
           │             │              │
           │    ┌────────┼────────┐     │
           │    ▼        ▼        ▼     │
           │  [Cortex] [Python] [Web]   │
           │  [Memory] [Sandbox] [Search]│
           │                            │
           └──────────────┬─────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────┐
│                   RESPONSE TO YOU                       │
│         Final answer streamed back in real-time         │
└─────────────────────────────────────────────────────────┘

                ═══ ALWAYS RUNNING IN BACKGROUND ═══
          [Cortex Watcher] [Dream Monitor] [Predictive Engine]
```

---

## The Seven Core Systems

### 1. The Language Interceptor

Before anything else happens, every message you type passes through a **pre-processing interceptor**. This layer has one job: look for special trigger commands.

- If you type `!research <topic>`, the interceptor short-circuits everything else and spawns a deep research background task.
- If you type `!forge <description>`, it immediately kicks off the Skill Forge to build a new tool.
- If you type `!run <workflow_name>`, it triggers a multi-step automated workflow.
- For anything else, the message passes through unchanged to the Intent Router.

This layer ensures that **power commands are always caught and acted on** before the AI model ever sees the text.

---

### 2. The Intent Router (The Sorter)

Once the message passes the interceptor, the Intent Router takes over. Its job is to answer one question: **"What does the user want to happen?"**

It classifies every input into exactly one of these categories:

| Intent | What it means |
|---|---|
| `casual_chat` | Normal conversation, explanation, or general knowledge |
| `query_cortex` | Look up something from local memory or files |
| `web_search` | Search the internet for live information |
| `run_python` | Write and execute a Python script |
| `traverse_graph` | Follow relationships between concepts in the knowledge graph |
| `execute_dag` | Run a complex pre-defined multi-step workflow |
| `deep_think` | Multi-part analysis requiring several tools in sequence |
| `memory_recall` | Retrieve something from the working conversation history |
| `system_command` | A direct system command like listing skills or ingesting files |
| `ask_clarification` | The request is ambiguous — ask the user to be more specific |

The router assigns a **confidence score** (0.0 to 1.0) to its classification. High-confidence decisions are acted on immediately. Low-confidence decisions trigger a clarification request.

The router uses two methods to classify:
- **Rule-based matching:** Fast keyword checks for common patterns (e.g., phrases like "search the web" always trigger web search, regardless of what the AI model thinks).
- **AI-based classification:** For ambiguous cases, the local AI model is asked to produce a structured classification decision.

A learned **routing weights** system also builds up over time — when the AI model confirms that a particular type of query consistently leads to a particular tool, that pattern gets reinforced. Over time, the router becomes faster and more accurate for your personal usage patterns.

---

### 3. The Orchestrator (The Brain)

For anything more complex than a simple chat response, the Orchestrator takes charge. It implements a **multi-step tool loop**:

1. It builds a plan by asking the local AI model what tools it needs to use to answer the question.
2. It runs those tools in sequence (web search → Python code → Cortex query, etc.).
3. It feeds each tool's results back into the AI model's context.
4. It keeps looping (up to 5 iterations) until the AI model decides it has enough information to give a final answer.
5. It streams the final answer back to you in real time.

The Orchestrator also manages **working memory** — a short-term record of the last few turns of conversation. This means Astra can refer back to something you said two messages ago without re-reading its entire memory system.

A key safety feature in the Orchestrator is the **Pydantic Gateway** — every tool call is validated against a strict schema before execution. If the AI model generates malformed instructions (e.g., badly formatted arguments), the gateway catches the error and bounces the correction back to the model for a retry, rather than crashing.

---

### 4. The Memory System — The Cortex

The Cortex is Astra's permanent, long-term memory. It is a **hybrid knowledge store** consisting of two cooperating databases:

**The Knowledge Graph (Structural Memory)**
- Every fact Astra learns is stored as a triple: `Subject → Relationship → Object`
  - Example: `"Bitcoin"` → `"is a type of"` → `"Cryptocurrency"`
- Concepts are nodes; relationships are edges between them.
- The graph allows Astra to follow chains of reasoning: "What is connected to X? And what is connected to those?"
- This is called **spreading activation** — starting at one concept and walking outward through its relationships to find related knowledge.

**The Vector Store (Semantic Memory)**
- Every document chunk is stored as a mathematical vector (an embedding).
- When you ask a question, the system finds the chunks whose *meaning* is closest to your question — not just chunks containing the exact words.
- This allows Astra to find relevant knowledge even when you phrase things differently than the original document.

Both stores are updated every time you feed new documents into the system. They are saved to disk and survive system restarts.

**The Cortex Watcher**
A background thread polls the document drop folder every hour. When it finds a new text or Markdown file, it automatically reads the file, extracts triplets of knowledge using the AI model, adds them to the knowledge graph, and archives the original file. The system processes files one at a time and respects a "cognitive lock" that prevents the watcher from trying to use the AI model at the same time the Orchestrator is using it.

---

### 5. The Tool Execution System

When Astra decides it needs to run code, it goes through a **three-stage safety pipeline**:

**Stage 1 — Code Generation**
The local AI model writes a Python script designed to solve the task.

**Stage 2 — Static Analysis (AST Scan)**
Before the code ever runs, it is scanned using Python's Abstract Syntax Tree (AST) parser. The scanner looks for any of the following and **blocks them immediately**:
- Dangerous system imports (`os`, `sys`, `subprocess`, `socket`, etc.)
- Dangerous function calls (`eval`, `exec`, `open`, `compile`)
- Attempts to access Python internals (`__globals__`, `__builtins__`, `__import__`)

If any of these are found, the code is rejected and the AI model is told to try again.

**Stage 3 — Sandboxed Execution**
Code that passes the static scan is written to a temporary isolated script with a unique name and executed as a completely separate child process. This child process:
- Has a strict time limit (10 seconds by default)
- Cannot communicate back to the parent Astra process except via its standard output
- Is automatically cleaned up after execution

The output of the execution is captured and fed back to the Orchestrator as a "tool result."

---

### 6. The Background Daemon Suite

Three background daemons run continuously while Astra is active, entirely invisible to the user:

**Dream Monitor**
The central daemon that governs all background activity. It watches for user inactivity. After 10 minutes of idle time, and only if hardware resources are safe (CPU below 85%, RAM below 90%, GPU VRAM below 85%, GPU temperature below 80°C), it triggers a sequence of maintenance cycles:
1. Self-reflection cycle (reviews its own behaviour log and writes corrections)
2. Auto-correction cycle (scans for broken skills and attempts repairs)
3. Skill Forge cycle (checks whether new permanent skills should be built)
4. Predictive pre-caching cycle (if it's early morning, generates the day's reports)

**Auto-Coder (Self-Repair)**
When the Dream Monitor activates, the Auto-Coder scans the skills manifest for any tool that has accumulated failure records. It takes the worst-offending broken tool, reads its source code and error log, and enters a **repair loop**:
- The Actor role: asks the AI model to produce a fixed version of the code.
- The Critic role: runs the fixed code in a sandbox to verify it actually works.
- Up to 3 repair attempts are made.
- If all attempts fail, the broken skill is quarantined and a report is generated.

The Auto-Coder also uses a **neuromodulation** system: it adjusts the AI model's "creativity setting" based on what type of error was encountered. Syntax errors get a lower creativity setting (the fix is usually specific and precise); logic errors get a higher creativity setting (a fresh approach is needed).

**Predictive Engine**
Between approximately 4 AM and noon, if Astra has not yet pre-cached content for that day, the Predictive Engine automatically runs the "Morning Brief" workflow. The output is dropped into the knowledge system so that when you sit down in the morning, Astra can answer questions about the day's content instantly, without you having to wait for it to search.

---

### 7. The Safety Layer

Astra's safety is enforced at multiple levels, not just one:

- **Input level:** The Language Interceptor parses commands before they reach the AI model.
- **Routing level:** The Intent Router validates that the classified action is one of a known, limited set.
- **Schema level:** The Pydantic Gateway validates every tool call argument before execution.
- **Code level:** The AST scanner blocks dangerous code patterns before any script runs.
- **Process level:** All code runs in isolated child processes with time limits.
- **Memory level:** Quarantine registries track files and skills that have failed repeatedly, preventing infinite retry loops.
- **Data level:** Atomic writes prevent corrupted state if the system crashes mid-save.

---

## How Astra Processes a Request, Start to Finish

Here is a complete example: You type **"Search the web for the latest news on quantum computing."**

1. **Interceptor:** Checks for `!` prefixes. None found. Passes the message through unchanged.
2. **Intent Router:** Detects the phrase "search the web." Immediately classifies intent as `web_search` with 100% confidence.
3. **Orchestrator:** Receives the `web_search` intent. Builds an initial message payload for the AI model including the current time and the user's working memory.
4. **AI Model:** Generates a structured `web_search` tool call with the query `"quantum computing latest news"`.
5. **Pydantic Gateway:** Validates the tool call arguments against the web search schema. They are valid.
6. **Web Engine:** Executes the search, collects results from live web sources, and returns a formatted result block.
7. **Orchestrator:** Appends the web results to the AI model's context. Asks the model: "Is this enough to answer? If so, give a final response."
8. **AI Model:** Reads the results, decides it has enough information, and generates a final natural-language summary.
9. **Orchestrator:** Streams the response back to the terminal in real-time, chunk by chunk.
10. **Working Memory:** The exchange (your question + Astra's answer) is stored in the short-term conversation buffer for future reference.

Total elapsed time: typically 5–15 seconds, depending on your hardware.

---

*Previous: [Document 1 — System Summary](./01_System_Summary.md)*
*Next: [Document 3 — Component Descriptions](./03_Component_Descriptions.md)*
