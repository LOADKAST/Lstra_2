# Document 6 — Glossary
## Simple Definitions of Astra's Key Concepts

---

This glossary explains every important Astra concept in plain English. Each definition includes a real-world analogy or example to make the idea concrete.

---

## Orchestrator

**What it is:**
The central controller of Astra. When you ask something that requires work — not just a quick chat reply — the Orchestrator takes over and manages the entire process from start to finish.

**Simple explanation:**
Think of the Orchestrator as a project manager. When you say "I need a report on the stock market," the project manager doesn't do all the work personally. Instead, they assign tasks: "You — search the web. You — run the calculation. You — write the summary." Then they collect all the results, review them, and hand you the final report. The Orchestrator does exactly this, using Astra's various tools as the workers.

**Key behaviour:**
The Orchestrator works in loops. It asks the AI model what tool to use next, runs that tool, shows the model the result, and repeats until the model has enough information to give a final answer. It runs up to 5 loops per request before stopping.

---

## Daemon

**What it is:**
A background program that runs silently and continuously while Astra is active, without any user interaction required.

**Simple explanation:**
A daemon is like a behind-the-scenes crew member in a theatre production. While you (the audience) watch the show (the conversation), the crew is constantly working in the background — changing sets, adjusting lights, preparing for the next scene. You never see them, but the show wouldn't work without them.

**Astra's daemons:**
- **Cortex Watcher:** Constantly watches for new documents to ingest.
- **Dream Monitor:** Watches for idle time and triggers background maintenance.
- **Predictive Engine:** Pre-generates content at scheduled times (e.g., Morning Brief at 4 AM).

**Example:** When you drop a document into the Cortex Drop Zone and walk away, you don't do anything else. The daemon notices the new file within an hour, reads it, extracts knowledge from it, and adds everything to Astra's memory — all without you touching the keyboard.

---

## Memory Graph

**What it is:**
The core of Astra's long-term memory. A memory graph (also called a knowledge graph or the "Cortex") is a data structure that stores facts as a web of connections between concepts.

**Simple explanation:**
Imagine a giant corkboard with sticky notes — one note per concept or entity (a person, a place, an idea). Between the notes, you draw arrows labelled with the relationship. "Warren Buffett" → [arrow: "is known for"] → "value investing". "Tesla" → [arrow: "was founded by"] → "Elon Musk". Now imagine millions of notes and millions of arrows. That is the memory graph.

The power of a graph (versus a simple list) is that you can follow chains: Start at "Elon Musk", follow arrows to "Tesla", follow more arrows to "electric vehicles", follow more arrows to "battery technology" — and so on. This is how Astra finds connections between things even when you didn't explicitly ask.

**Key properties:**
- **Nodes:** Individual concepts or entities (people, places, events, ideas).
- **Edges:** The relationships between nodes (e.g., "is a type of", "was founded by", "relates to").
- **Frequency:** Nodes and edges track how often they appear across documents — more frequent = more important.
- **Recency:** Each node is timestamped with when it was last mentioned.

**Example:** You ingested a book on history last year and a news article today. Both mention "the Cold War." In the memory graph, "Cold War" has a high frequency count and edges connecting it to everything both documents said about it.

---

## Semantic Search

**What it is:**
A way of finding information based on *meaning*, not just exact words.

**Simple explanation:**
Traditional search is like looking for a needle in a haystack by colour: you specify "red needle" and find only red needles. Semantic search is like describing what you want to do with the needle — "I need to sew something" — and finding needles, thread, sewing machines, and tailors, even if none of those words matched exactly.

Astra uses semantic search in its vector store. Every document chunk is converted into a mathematical representation of its meaning (a "vector"). When you ask a question, the question is also converted into a vector, and the system finds the chunks whose meaning is mathematically closest to your question.

**Why it matters:**
You can ask "What did the book say about getting rich slowly?" and Astra will find passages from a document about compound interest, even if the phrase "getting rich slowly" never appeared in that document. The *meaning* matched.

**Example:**
- You asked: "How do companies grow over time?"
- The relevant chunk in your document said: "Organisations scale through incremental revenue expansion and talent acquisition."
- Semantic search finds this match. Traditional keyword search would miss it.

---

## Spreading Activation

**What it is:**
The way Astra searches its memory graph by starting at one concept and "spreading out" to connected concepts, like ripples in a pond.

**Simple explanation:**
Imagine you drop a stone in a still pond. The ripple starts at one point and spreads outward in all directions. Spreading activation works the same way in a memory graph. You start at a node (say, "Quantum Computing"), then activate its neighbours ("IBM", "Cryptography", "Qubits"), then their neighbours ("RSA Encryption", "Superconductors"), and so on.

This is how Astra can answer questions about things that are *related* to what you asked, not just exact matches.

**How far it spreads:**
Astra currently activates two "degrees" of separation — the directly connected neighbours (first degree) and their neighbours (second degree). This keeps results focused and relevant without spiralling into everything tangentially related.

**Example:**
- You ask: "What do you know about Tesla?"
- First degree from "Tesla": Electric vehicles, Elon Musk, Autopilot, Gigafactory.
- Second degree from "Elon Musk": SpaceX, Twitter, Mars colonisation.
- Astra shows you all of these, giving a rich picture of connected knowledge.

---

## Neuromodulation

**What it is:**
Astra's system for dynamically adjusting how "creative" or "precise" the AI model is, based on what type of problem it is currently trying to solve.

**Simple explanation:**
Think of it like adjusting the temperature on a stove. When you need something exact — boiling water at exactly 100°C — you use a precise, low, controlled heat. When you need to improvise — "I have leftover vegetables, what can I cook?" — you turn up the creativity, use high heat, and experiment.

In AI terms, this "temperature" setting controls how much randomness is allowed in the AI model's responses. Low temperature = focused and precise. High temperature = exploratory and creative.

Astra's neuromodulation system automatically adjusts this temperature based on the error type:
- **Syntax error, name error, type error** (clear, specific bugs) → Lower temperature. Be more precise.
- **Logic errors, mysterious crashes, attribute errors** (unclear problems) → Higher temperature. Try a fresh approach.

**Why this matters:**
Without neuromodulation, the Auto-Coder might try the exact same fix three times in a row and fail three times. With neuromodulation, the second and third attempts are meaningfully different — increasing the chance that one of them works.

**Example:** A skill fails with a `NameError: 'result' is not defined`. Neuromodulation sets the temperature to very low (0.1), telling the AI: "This is a specific mistake — look carefully and fix exactly this." The AI rewrites the specific line that was missing, rather than rewriting the whole function.

---

## Skill Forge

**What it is:**
The part of Astra that watches what you do repeatedly and builds a permanent, reusable tool for it automatically.

**Simple explanation:**
Imagine you are an intern, and every Friday you are asked to compile the weekly sales report manually. After the third time, a smart manager notices and says: "Let me build a spreadsheet template that does this automatically." The Skill Forge is that smart manager. It watches Astra's temporary, throwaway scripts and, when it notices a pattern, turns that pattern into a permanent tool.

**Two modes:**
- **Passive (Automatic):** During Dream Mode, the Forge reviews Astra's script history. If the same task type has been solved 3+ times, it writes a permanent skill automatically. This happens without any user input.
- **Active (On-Demand):** You type `!forge <description>` and a skill is built immediately.

**Safety process for both modes:**
1. The AI model writes the skill code.
2. The static AST scanner checks for dangerous patterns (if any found, the skill is rejected).
3. The skill is executed in the sandbox as a dry run.
4. If the dry run succeeds, the skill is saved to the library.

**Example:** You asked Astra to fetch the Bitcoin price three times over a week. The Skill Forge detects this pattern, writes a `bitcoin_price_fetcher` skill, saves it, and clears the history. Next time you ask, instead of regenerating the script from scratch, Astra simply calls `/run_skill bitcoin_price_fetcher`.

---

## Dream Mode

**What it is:**
Astra's autonomous self-improvement cycle that runs during idle periods when hardware resources are free.

**Simple explanation:**
Humans sleep and dream — and during sleep, the brain consolidates memories, repairs cognitive pathways, and processes experiences from the day. Dream Mode is Astra's equivalent. When you are not using it, Astra uses the free time and resources to do maintenance, learning, and improvement work that would slow down your conversation if done in real-time.

**What happens during Dream Mode:**
1. **Self-Reflection:** Astra reviews its own recent behaviour log. It asks the AI model: "What patterns of failure or inefficiency did you notice? Write one corrective rule." That rule is added to the long-term memory as a lesson.
2. **Auto-Correction:** The broken skills in the library are reviewed and repair attempts are made.
3. **Skill Forge:** The sandbox history is analysed and new permanent skills are forged if patterns are found.
4. **Predictive Pre-Caching:** If it's early morning, the daily briefing is generated proactively.

**Trigger conditions:**
- 10+ minutes of user inactivity.
- CPU below 85%.
- RAM below 90%.
- GPU VRAM below 85%.
- GPU temperature below 80°C.

**Example:** You ask Astra five questions, then go to lunch for 45 minutes. After 10 idle minutes, Dream Mode activates. By the time you return, two broken skills have been repaired, one new skill has been forged from your recent session's patterns, and any new documents in the Drop Zone have been processed.

---

## Reflex Arcs

**What it is:**
The rule-based, fast-path classification shortcuts in the Intent Router — routing decisions that are made in milliseconds based on simple keyword matching, bypassing the AI model entirely.

**Simple explanation:**
A biological reflex arc is a nervous system shortcut. When you touch something hot, you don't wait for your brain to process the sensation and decide to pull away — your spinal cord reacts instantly. The response is automatic, fast, and does not require conscious thought.

Astra's reflex arcs work the same way. Certain phrases are so clearly associated with a specific action that the system does not need to consult the AI model — it routes immediately:

| Phrase detected | Instant action |
|---|---|
| "search the web" | Routes to `web_search` |
| "write a Python script" | Routes to `run_python` |
| "read my files" | Routes to `query_cortex` |
| "hi", "hello", "thanks" | Routes to `casual_chat` |
| `/ingest` | Routes to `system_command` |

**Why this matters:**
Speed and reliability. Every time a reflex arc fires, the AI model is not consulted for routing — saving several seconds of latency. These fast paths also serve as guardrails: a reflex cannot be overridden by a cleverly worded prompt that tries to confuse the router.

**Example:** You type "search online for the latest SpaceX launch news." The word "search online" triggers the web search reflex arc. The route is decided in under 1 millisecond. The AI model is consulted only to execute the search, not to decide that a search is needed.

---

## Zero-Trust Sandbox

**What it is:**
The secure execution environment where all Python code runs, built on the principle that no code is trusted until it has been proven safe.

**Simple explanation:**
"Zero trust" means: nothing and no one gets permission by default. Every piece of code must prove it is safe before it is allowed to run, and even then it runs in a locked room where it cannot affect anything outside.

Astra's zero-trust sandbox enforces this through two layers:

**Layer 1 — Static Analysis (Before the code runs):**
The AST scanner reads the code like a security auditor reading a contract — looking for clauses that are not allowed. Any forbidden pattern (dangerous imports, system calls, interpreter tricks) causes immediate rejection.

**Layer 2 — Process Isolation (While the code runs):**
If the code passes Layer 1, it executes in a completely isolated child process:
- It cannot communicate with the parent Astra process except via its output.
- It has a hard time limit (10 seconds). Anything that takes longer is killed.
- It uses its own environment — it cannot see Astra's internal state, memory, or file access.
- The temporary script file it runs from is deleted immediately after execution.

**The "trust ladder" for code:**
1. AI model generates code.
2. AST validator checks the code. (Failed = rejected entirely.)
3. Sandbox executes the code in isolation. (Failed = error returned to Orchestrator, not to the system.)
4. Output captured and returned.

**Example:** The AI model generates a script that accidentally (or deliberately) contains `import os; os.system("rm -rf /")`. The AST scanner detects `import os` on line 1 and blocks the entire script immediately. The sandbox is never reached. The error is sent back to the AI model with a note to try again without system imports.

---

*Previous: [Document 5 — Operational Guide](./05_Operational_Guide.md)*

---

## Quick Reference Summary

| Term | One-Sentence Definition |
|---|---|
| Orchestrator | The project manager that coordinates all tool calls and assembles the final answer |
| Daemon | A silent background process that runs continuously without user interaction |
| Memory Graph | A web of connected facts stored as nodes and relationships that form Astra's permanent memory |
| Semantic Search | Finding information by meaning rather than exact word matching |
| Spreading Activation | Walking outward through the memory graph from a starting concept to find connected knowledge |
| Neuromodulation | Dynamically adjusting the AI model's creativity level based on the type of error being solved |
| Skill Forge | The system that detects repeated task patterns and builds permanent reusable tools automatically |
| Dream Mode | Astra's idle-time self-improvement cycle covering self-reflection, repairs, forging, and pre-caching |
| Reflex Arcs | Fast keyword-based routing shortcuts that bypass the AI model for known, unambiguous commands |
| Zero-Trust Sandbox | The isolated, time-limited execution environment where all code runs after passing a security scan |
