# Document 5 — Operational Guide
## How Astra Behaves Over Time

---

## Overview

Astra is not just a chat tool — it is an operating system that continuously learns, maintains itself, and adapts to your usage patterns. This document explains what Astra does *on its own*, in the background, over hours, days, and weeks of use.

---

## 1. How Background Daemons Work

Astra launches three background daemons the moment it starts. These daemons run silently in parallel with every conversation, all the time.

### The Cortex Watcher

**What it does every hour:**
1. Checks the Cortex Drop Zone folder for new `.txt` or `.md` files.
2. Checks whether the AI model is currently busy handling a user request (the "cognitive lock").
3. If the model is free, it begins processing any waiting documents.
4. Each document is read, chunked into segments, and each chunk is analysed by the AI model for knowledge extraction.
5. Extracted knowledge is written into both the knowledge graph and the vector store.
6. The processed file is moved to the archive. Failed files go to the error folder.

**Resource impact:** Moderate, but only during ingestion. The cognitive lock ensures this never competes with your active conversations.

**What you see:** Occasional log lines beginning with `[CORTEX]` or `[CORTEX WATCHER]`.

---

### The Dream Monitor

**What it watches:**
- Your last activity time (the clock resets every time you type something).
- CPU load (must be below 85%).
- RAM utilisation (must be below 90%).
- GPU VRAM usage (must be below 85%).
- GPU temperature (must be below 80°C).

**What triggers Dream Mode:**
- At least 10 consecutive minutes without any user input, AND
- All hardware metrics in safe range simultaneously.

**What runs during Dream Mode (in order):**
1. Self-Reflection Cycle
2. Auto-Correction Cycle
3. Skill Forge Cycle
4. Predictive Pre-Caching Cycle (only between 4 AM–noon, and only once per day)

**Dream Mode runs once per idle block.** If you type something, the idle timer resets, and the next Dream Mode will not trigger until another 10 idle minutes pass.

**What you see:** Log lines beginning with `[DREAM MODE]`.

---

## 2. How Memory Grows and Prunes Itself

### Growth (Adding Knowledge)

Every document you add to the Drop Zone expands the Cortex. The growth process works as follows:

1. **Text chunking:** Long documents are split into segments. This ensures the AI model can process each piece in detail without losing context.
2. **Triplet extraction:** For each chunk, the AI model identifies `Subject → Relationship → Object` triplets.
   - Example: From a business article — `"Amazon"` → `"was founded by"` → `"Jeff Bezos"`
3. **Node frequency tracking:** Every time a concept appears in a new document, its `frequency` counter increases. Frequently-mentioned concepts are treated as more important.
4. **Recency tracking:** Each node and relationship is timestamped. More recently referenced concepts are weighted higher in relevance scoring.
5. **Vector embedding:** Each text chunk is converted into a mathematical vector and stored for semantic search.

Over time, Astra's knowledge graph becomes richer, more connected, and more useful.

### Pruning (Removing Stale Knowledge)

The Cortex has a built-in **compaction** process (called Synaptic Pruning) that runs during deep maintenance cycles:

1. **Stale edge removal:** Relationships between concepts that have not been referenced in the configured retention period (default: 100 days) are flagged for pruning.
2. **Entity resolution:** The AI model reviews similar-sounding concepts to determine whether they are the same thing (e.g., "ML" and "Machine Learning"). Confirmed duplicates are merged, with edges re-pointed to the canonical name.
3. **Orphaned node removal:** Concepts that have no remaining relationships after pruning are removed.

**The result:** The knowledge graph stays focused on what is relevant to your recent work and interests, rather than accumulating unlimited noise.

---

## 3. How Astra Fixes Its Own Code

This process is called the **Actor-Critic Loop** and runs automatically during every Dream Mode cycle.

### Step 1: Triage

The Auto-Coder scans the skills manifest and identifies all skills with a recorded failure count greater than zero. It sorts them from most broken to least broken. The single most problematic skill becomes the target for this cycle.

### Step 2: Diagnosis

The Auto-Coder reads:
- The skill's current source code
- The exact error message from the last failure

### Step 3: The Actor (Writing a Fix)

The AI model is given the broken code and the error trace and is told: "Fix this." It generates a new version of the script.

### Step 4: The Static Critic (Safety Check)

Before the fixed code is ever executed, it is scanned by the AST validator. This check ensures the fix did not accidentally introduce any dangerous patterns (dangerous imports, system calls, etc.). If issues are found, the fix is rejected immediately and the error is sent back to the Actor for another attempt.

### Step 5: The Dynamic Critic (Execution Test)

If the static scan passes, the fixed code is executed in the sandbox with test inputs. The result is:
- **Exit code 0 (success):** The fix is accepted. The corrected code is atomically written over the original. The failure counter is reset to zero.
- **Non-zero exit code (failure):** The error output becomes the new error trace for the next repair attempt.

### Step 6: Neuromodulation (Adaptive Creativity)

On each failed repair attempt, the neuromodulation controller analyses the *type* of error:

- **Syntax errors, name errors, type errors** (specific problems with clear fixes): The AI model's creativity is *lowered* — it should be more precise and focused.
- **Attribute errors, logic errors, mysterious failures**: The AI model's creativity is *raised* — it should try a different approach entirely.

This prevents the AI from stubbornly trying the same wrong fix multiple times.

### Step 7: Circuit Breaker

After 3 failed attempts, the Auto-Coder trips the circuit breaker:
- A detailed quarantine report is written (describing the skill name, all errors encountered, and the final broken code).
- The report is dropped into the Cortex so you can review it.
- The skill is flagged as quarantined.

The human operator can then review the quarantine report and decide whether to manually fix the skill or delete it.

---

## 4. How Astra Builds New Tools

New tools (Skills) are built through two separate pathways.

### Passive Skill Forging (Automatic, During Dream Mode)

Every time the Orchestrator runs a throwaway Python script in the sandbox and it succeeds, the script's task description and code are logged to a telemetry file. This log is never visible to the user directly — it is Astra's private engineering notebook.

During Dream Mode, the Skill Forge reads this log and asks:
- "Has a similar task been solved three or more times?"
- If yes: "Write me a clean, generalised, permanent version of this solution."

If the AI model confirms a pattern exists, it generates a reusable skill with a standard entry point. That skill is validated and tested. If it passes, it is saved to the Skills Library and the log is cleared.

**The result:** Skills the user never explicitly requested accumulate automatically, making Astra progressively faster and more capable at the user's specific recurring tasks.

### Active Skill Forging (On-Demand)

When you type `!forge <description>`, the Skill Forge skips the pattern-detection step and immediately generates the requested tool. The same validation and testing pipeline applies — the code must pass the security scan and a sandbox test run before it is saved.

**On success:** A message is queued back to the interface: "JIT Forge Complete! New skill is online."
**On failure:** An error report is queued back explaining what went wrong. The failed code is not saved.

---

## 5. How Astra Handles Errors

Astra is designed with a **layered error containment strategy**. Errors at one level do not cascade to crash the entire system.

### Routing Errors
If the Intent Router fails to classify a request, it defaults to `casual_chat`. Astra will attempt a direct conversation response rather than crashing.

### Tool Execution Errors
If a tool call fails (bad code, web search fails, Cortex returns nothing), the Orchestrator catches the error, includes the error message in the AI model's context, and gives the model a chance to try a different approach. The user sees a system log note.

### Code Validation Errors (Pydantic Gateway)
If the AI model generates a tool call with invalid argument formatting, the Pydantic Gateway intercepts it, formats the error into a corrective prompt, and bounces it back to the model. The model is effectively told: "Your JSON was wrong, fix it." This happens automatically without user visibility.

### Sandbox Execution Errors
If a script fails in the sandbox, the exit code, standard output, and error output are all captured and returned to the Orchestrator as a "tool result" rather than an exception. The system continues running.

### Cortex Errors
If the vector store fails to initialise, the Cortex falls back to graph-only mode. If the graph itself is empty or the query returns no results, a clear informational message is returned rather than an empty response.

### Torn Commit Recovery
If Astra crashes mid-way through saving new knowledge (a "torn commit"), it detects the incomplete save on the next startup and performs an automatic rollback. The system returns to the last stable state. No data is permanently lost.

### Quarantine Systems
Both the file ingestion pipeline and the skills system have quarantine mechanisms. Files or skills that repeatedly fail processing are isolated and flagged rather than allowed to endlessly re-trigger errors.

---

## 6. How Astra Manages Safety

Safety in Astra is not a single check — it is enforced at every stage of every pipeline.

### Intent-Level Safety
The Intent Router limits what actions Astra can take. It cannot be convinced to "become" a different AI, ignore its safety rules, or perform undefined operations. All actions map to a fixed list of known, safe intent types.

### Code-Level Safety (AST Scanning)
Before any Python code runs, it is parsed by the Abstract Syntax Tree (AST) scanner. The scanner blocks:
- **Dangerous imports:** `os`, `sys`, `subprocess`, `socket`, `shutil`, `ctypes`, `multiprocessing`, `threading`, `requests`, `urllib`, `pathlib`, `pickle`, and others.
- **Dangerous function calls:** `eval()`, `exec()`, `compile()`, `open()`, `__import__()`
- **Python introspection attacks:** Access to `__globals__`, `__builtins__`, `__closure__`, `__code__`, `__subclasses__`
- **Import smuggling:** Attempting to access dangerous modules via `getattr()` reflective calls

Any code containing these patterns is **rejected before execution** and never reaches the sandbox.

### Process-Level Safety (Sandbox Isolation)
Code that passes the AST scan runs in a completely isolated child process:
- Strict 10-second execution timeout
- No shared memory with the main Astra process
- The child process cannot communicate with Astra except through its standard output
- The temporary script file is deleted immediately after execution

### Data-Level Safety (Atomic Writes)
All file saves in Astra (knowledge graph, skills manifest, skill code files) use **atomic writes** — the data is first written to a temporary file with a unique name, then renamed over the target file. This is an OS-level operation that is effectively instantaneous, meaning the target file is either fully written or untouched. There is no state where a file contains a partial write.

### Rate Limiting and Circuit Breakers
The Auto-Coder, Skill Forge, and Cortex Watcher all have circuit breakers that stop retrying after a defined number of failures. This prevents runaway loops where a broken component consumes all resources indefinitely.

---

## 7. How Astra Schedules Tasks

Astra's scheduling is driven by the **Dream Monitor** and the **Predictive Engine**.

### Reactive Scheduling (Dream Monitor)
Dream Mode is triggered reactively: 10 minutes of idle time → hardware check → if safe, run maintenance. This is event-driven, not clock-driven. Astra does not run Dream Mode every night at a fixed time — it runs whenever the right conditions are met.

Each Dream Mode session runs the full maintenance sequence *once* (self-reflection → repair → forge → predict). After the sequence completes, the Dream Monitor marks the session as "dreamed" and will not run again until you next become active and then idle again.

### Predictive Scheduling (Chronos Engine)
The Predictive Engine is calendar-aware. It checks:
- Is the current hour between 4 AM and noon?
- Has the Morning Brief already been pre-cached today?

If both conditions are met (hour in range AND not yet cached today), it runs the Morning Brief workflow regardless of what triggered Dream Mode. This ensures the briefing is ready before you start your day.

The "pre-cached today" state is stored in a small file and resets each calendar day.

### Routing Weight Decay
The routing weights system continuously decays over time. Weights from routing events that have not been reinforced recently gradually fade, preventing old patterns from permanently dominating routing decisions. New patterns replace old ones as your usage evolves.

---

## Timeline: What Astra Does While You Sleep

| Time | What Astra Is Doing |
|---|---|
| T+0 | You close your laptop / stop typing |
| T+5 min | Dream Monitor checks hardware — may defer if load is high |
| T+10 min | Dream Mode activated (if hardware is safe) |
| T+10 to T+20 min | Self-reflection cycle: reviews recent behaviour log, writes corrections to memory |
| T+20 to T+40 min | Auto-correction cycle: triages broken skills, attempts repairs |
| T+40 to T+60 min | Skill Forge cycle: analyses sandbox history, builds new permanent skills if patterns found |
| T+60 min | Cortex Watcher cycle: processes any documents in the Drop Zone |
| 4:00 AM | Predictive Engine: runs Morning Brief workflow, drops output into Cortex |
| 5:00 AM | Morning Brief document ingested into knowledge graph by Cortex Watcher |
| Morning | You sit down — Astra greets you, Morning Brief is ready, memory is updated |

---

*Previous: [Document 4 — User Manual](./04_User_Manual.md)*
*Next: [Document 6 — Glossary](./06_Glossary.md)*
