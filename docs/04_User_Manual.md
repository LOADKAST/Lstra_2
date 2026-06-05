# Document 4 — User Manual
## How to Use Astra

---

## Getting Started

### Starting Astra

To launch Astra, open a terminal in your Astra folder and run the main startup command. Astra will:
1. Load its long-term memory (the Cortex) — this may take a few seconds on first run.
2. Start all background daemons (Cortex Watcher, Dream Monitor).
3. Display a command prompt where you can begin typing.

Once you see the prompt, Astra is ready. You do not need to "connect" to anything — the AI model runs entirely on your local machine.

---

### Your First Conversation

Simply type your message and press Enter. There is no special syntax required for basic conversation.

**Example:**
```
You: Hello! What can you do?
Astra: I'm Astra — your local autonomous AI. I can answer questions from your 
       documents, search the web, run calculations, write code, and learn new 
       skills over time. What would you like to do?
```

Astra automatically detects the tone of your message:
- **Technical question?** It will respond in a precise, engineer-friendly style.
- **Creative request?** It will respond in a more expansive, engaging style.
- **Quick question or small talk?** It will be brief and direct.

You do not need to tell Astra which mode to use — it infers this from what you write.

---

## Talking to Astra

### Normal Conversation

Just talk. Astra handles:
- **General knowledge questions:** "What is quantum entanglement?"
- **Explanations:** "Explain compound interest to me like I'm 10."
- **Opinions and analysis:** "What are the pros and cons of electric vehicles?"
- **Creative writing:** "Write a short story about a robot who discovers music."
- **Math and logic:** "What is 15% of $2,400?"

For any of these, simply type your question naturally.

---

### Asking Astra to Search the Web

If you want Astra to look something up live, mention "search" or "look up" in your request:

```
You: Search the web for the latest news on artificial intelligence.
You: Look up the current price of gold.
You: What can you find online about climate change in 2025?
```

Astra will:
1. Run a live web search.
2. Collect the results.
3. Summarise the most relevant information for you.

---

### Asking Astra to Run Calculations or Scripts

For tasks that require actual computation, file operations, or live data fetching:

```
You: Write a Python script to calculate the compound interest on $10,000 at 5% for 10 years.
You: Use Python to list all files in my downloads folder.
You: Fetch the current Bitcoin price from the web.
```

Astra will:
1. Write the required script.
2. Run it in a secure sandbox.
3. Show you the output.

> **Safety note:** All code is scanned before running. Astra cannot run scripts that access your file system, open network connections outside its sandbox, or modify its own core systems.

---

### Referring to Previous Messages

Astra remembers the last several messages within a session. You can refer back naturally:

```
You: Tell me about the Roman Empire.
Astra: [gives a summary]
You: Now focus specifically on their military tactics.
Astra: [follows up on the same topic without you having to repeat "Roman Empire"]
```

This short-term memory resets when you close Astra. Long-term memory (from your documents) is permanent.

---

## Uploading Documents to Astra's Memory

### The Cortex Drop Folder

Astra has a special folder called the **Cortex Drop Zone**. Any `.txt` or `.md` (Markdown) file you place in this folder will be automatically read and added to Astra's permanent memory — without you having to type any commands.

**How to use it:**
1. Save or copy any text or Markdown document into the Cortex Drop Zone folder.
2. Astra's background watcher checks this folder once per hour.
3. After the next check, the document is read, its knowledge is extracted, and it is archived.
4. From that point on, you can ask Astra questions about the document's content.

**What file types work:**
- `.txt` — Plain text files
- `.md` — Markdown formatted files

**What happens to the original file:**
After ingestion, the file is moved to an archive folder. It is not deleted. If ingestion fails, it is moved to an error folder for your review.

### Manual Ingest

If you don't want to wait for the next hourly check, type:

```
You: /ingest
```

This immediately triggers the Cortex to process anything currently in the Drop Zone.

---

## How Astra Remembers Things

### Short-Term Memory (Current Session)
Astra keeps a rolling record of the last several messages in your current conversation. This lets you have natural, contextual conversations without repeating yourself.

**Limitation:** This memory is lost when Astra is restarted.

### Long-Term Memory (The Cortex)
Every document you ingest becomes part of Astra's permanent knowledge graph. Astra can recall facts from documents ingested months ago. This memory grows and is never lost between restarts.

**How to query it:**
```
You: What do my files say about investing in index funds?
You: Do I have any documents about machine learning?
You: Tell me more about the book on stoicism I uploaded.
```

Astra will automatically search its knowledge graph when it detects you are asking about something from your local documents.

### Teaching Astra New Facts

Simply have a conversation. Anything you discuss may inform future behaviour. You can also deliberately tell Astra things:

```
You: Remember that my investment horizon is 20 years and I prefer low-risk strategies.
```

For the most reliable long-term retention, write key facts into a `.txt` file and add it to the Drop Zone.

---

## Special Commands

### System Commands (Type Exactly)

These commands do not go through normal AI processing — they are intercepted directly:

| Command | What it does |
|---|---|
| `/ingest` | Immediately processes all files in the Cortex Drop Zone |
| `/cortex` | Displays information about the current state of the knowledge graph |
| `/skills` | Lists all permanently saved skills Astra has built |
| `/weights` | Shows the current routing preference weights |
| `exit` or `/exit` | Closes Astra cleanly |

### Skill Commands

| Command | What it does |
|---|---|
| `/run_skill <name>` | Runs a named skill with no arguments |
| `/run_skill <name> {"key": "value"}` | Runs a named skill with JSON arguments |
| `/save_skill <name> <description>` | Saves a manually created skill |

**Example:**
```
You: /run_skill compound_interest_calculator {"principal": 10000, "rate": 0.05, "years": 10}
```

### Bang Commands (Trigger Special Modes)

Bang commands start with `!` and launch special autonomous behaviours:

| Command | What it does |
|---|---|
| `!research <topic>` | Launches a deep background research task on the topic |
| `!forge <description>` | Immediately creates a new permanent skill on demand |
| `!run <workflow_name>` | Runs a predefined multi-step workflow by name |

**Examples:**
```
You: !research quantum computing breakthroughs in 2025
You: !forge a tool that fetches the weather for any city
You: !run morning_brief
```

---

## Advanced Features

### Skill Forge — Building Custom Tools

The Skill Forge is Astra's ability to write permanent, reusable tools. There are two ways to use it:

**1. Ask Astra to do something repeatedly — it will build the tool automatically.**

Over time, if Astra notices it keeps running the same type of script (e.g., fetching stock prices), it will automatically write and save a proper skill for it during Dream Mode. Next time you ask, it will call the skill instead of re-writing the script from scratch.

**2. Request a tool immediately with `!forge`:**

```
You: !forge a tool that converts temperatures between Celsius and Fahrenheit
```

Astra will write the tool, test it in the sandbox, and — if it passes — save it to the Skills Library. You can then call it by name any time:
```
You: /run_skill temperature_converter {"celsius": 100}
```

---

### Dream Mode — Astra's Idle Intelligence

Dream Mode activates automatically when:
- Astra has been idle for 10 or more minutes
- Your computer's hardware is not under heavy load

During Dream Mode, Astra:
- Reviews its own recent behaviour and writes corrections to its long-term memory
- Scans its skills library for broken tools and attempts to fix them
- Checks for new repetitive patterns to forge into permanent skills
- Pre-generates your Morning Brief (between 4 AM – noon)

**You do not need to do anything to enable Dream Mode.** It runs silently in the background. You will see status messages printed to the terminal if Dream Mode activates while you are watching.

---

### Research Mode — Deep Background Research

When you need thorough research on a topic (not just a quick web search), use:

```
You: !research the history and current state of fusion energy
```

This spawns a background research task that:
1. Searches multiple sources
2. Collects and organises information
3. Drops the compiled results into the Cortex Drop Zone as a document
4. That document is automatically ingested into your permanent memory

The results are available for you to read and query at any time.

---

### Graph Traversal — Connecting the Dots

If you want Astra to map out how concepts in your knowledge base are connected:

```
You: Trace the relationships between quantum computing and cryptography in my documents.
You: What connects Elon Musk to renewable energy in my files?
You: Show me the graph of concepts related to machine learning.
```

Astra will walk its knowledge graph, follow edges between nodes, and describe how the concepts are connected across all your ingested documents.

---

### Workflow Automation — Multi-Step Pipelines

For complex, pre-defined sequences of tasks:

```
You: Run the morning brief workflow.
You: Execute the intelligence brief.
You: !run morning_brief
```

These workflows run multiple steps automatically (search → fetch → calculate → summarise → report) and return a comprehensive result.

---

## Troubleshooting

### Astra Is Taking a Long Time to Respond

**Possible cause:** The AI model is running a complex reasoning process or the machine is under load.

**What to do:**
- Wait — responses can take 10–60 seconds depending on the task and your hardware.
- If nothing happens after 2 minutes, press Enter once. Sometimes the model stalls.
- Check if Dream Mode is running in the background (look for `[DREAM MODE]` messages). If so, it may be competing for GPU resources.

---

### Astra Says "Cortex is Empty" or "Data Unavailable"

**Possible cause:** No documents have been ingested yet, or the knowledge graph is still being built.

**What to do:**
1. Add documents to the Cortex Drop Zone.
2. Type `/ingest` to process them immediately.
3. Wait a minute for ingestion to complete, then ask your question again.

---

### Astra Gives a Wrong or Outdated Answer

**Possible cause:** The information in the knowledge graph is outdated, or Astra is relying on the AI model's built-in knowledge rather than your documents.

**What to do:**
- For live data (news, prices), use: `Search the web for [your topic]`
- For document-based questions, make sure the relevant document has been ingested.
- You can correct Astra directly: "That's not right — [correct information]."

---

### A Skill Is Not Working

**Possible cause:** The skill code has a bug that was not caught during creation.

**What to do:**
1. Note the skill name.
2. The Auto-Coder will automatically attempt to fix it during the next Dream Mode cycle.
3. If you need it working immediately, type: `!forge [description of what the skill should do]` to create a fresh version.

---

### Astra Is Not Picking Up Files From the Drop Zone

**Possible cause:** The Cortex Watcher only checks once per hour by default.

**What to do:**
- Type `/ingest` to trigger immediate processing.
- Make sure the files are in `.txt` or `.md` format.
- Check the Cortex error folder — if your file is there, it may have had a format problem.

---

## Frequently Asked Questions

**Q: Does Astra require an internet connection?**
A: For basic conversation, memory queries, code execution, and skill management — no. For web search and research tasks — yes.

**Q: Is my data private?**
A: Yes. Astra runs the AI model locally on your machine. Your documents and conversations are never sent to any cloud service.

**Q: How many documents can the Cortex hold?**
A: There is no hard limit. The knowledge graph grows as you add documents. Very large collections may cause queries to take slightly longer, but the system is designed to handle large knowledge bases.

**Q: What happens to the Cortex if Astra crashes?**
A: The Cortex uses atomic writes — every save is done safely so that a crash mid-save does not corrupt the data. On restart, if any incomplete operations are detected, they are automatically rolled back.

**Q: Can Astra harm my computer?**
A: The code sandbox blocks all dangerous operations (file system access, network connections outside the sandbox, system calls). Astra cannot modify its own core files or access files outside its designated working area through code execution.

**Q: Can I run Astra on multiple computers?**
A: The knowledge graph and skills are stored in regular files, so they can be copied between machines. However, running two Astra instances simultaneously against the same files is not recommended.

**Q: How do I add my own skills manually?**
A: Type `/save_skill <name> <description>`, then when prompted, provide the Python code. The code must define a `run(args: dict)` function as its entry point.

**Q: How long does it take for Dream Mode to kick in?**
A: 10 minutes of idle time. You can leave Astra running overnight and it will perform several maintenance cycles.

**Q: Can I stop Dream Mode?**
A: There is no manual toggle for Dream Mode — it is entirely automatic and hardware-safe. If you need your machine's resources for another task, Astra's Dream Monitor will detect the load and defer.

---

*Previous: [Document 3 — Component Descriptions](./03_Component_Descriptions.md)*
*Next: [Document 5 — Operational Guide](./05_Operational_Guide.md)*
