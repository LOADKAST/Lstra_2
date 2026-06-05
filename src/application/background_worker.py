import asyncio
import json
from pathlib import Path
from application.orchestrator import AstraOrchestrator
import chainlit as cl

async def spawn_deep_research(topic: str, memory_manager, cortex_db):
    try:
        # Give immediate feedback if the context allows
        try:
            await cl.Message(content=f"*[SYSTEM] Headless Deep Researcher spawned for topic: {topic}. You may continue chatting.*").send()
        except Exception:
            pass # Ignore if no active UI context
            
        orchestrator = AstraOrchestrator(memory_manager, cortex_db)
        
        from application.dag_executor import DynamicDAGExecutor
        
        with open("data/dag_templates.json", "r", encoding="utf-8") as f:
            templates = json.load(f)
            
        dag_json = json.dumps({"steps": templates["deep_research"]["steps"]})
        
        # Inject the context topic into the JSON string before parsing it in executor
        dag_json = dag_json.replace("{{topic}}", topic)
        
        dag_executor = DynamicDAGExecutor(session_id="deep_research")
        final_output = dag_executor.execute_graph(dag_json)
                
        # Write to cortex_dropzone
        dropzone = Path(__file__).resolve().parent.parent.parent / "data" / "cortex_dropzone"
        dropzone.mkdir(parents=True, exist_ok=True)
        safe_topic = "".join(c if c.isalnum() else "_" for c in topic)
        file_path = dropzone / f"Research_Report_{safe_topic}.md"
        tmp_path = dropzone / f"Research_Report_{safe_topic}.tmp"
        
        with open(tmp_path, "w", encoding="utf-8") as f:
            f.write(final_output)
        
        import os
        # Atomic swap
        if os.name == 'nt' and file_path.exists():
            os.replace(tmp_path, file_path)
        else:
            tmp_path.rename(file_path)
            
        try:
            await cl.Message(content=f"*[SYSTEM] Deep Research complete! Saved to {file_path.name} in Cortex Dropzone.*").send()
        except Exception:
            pass # Ignore if no active UI context
            
    except Exception as e:
        try:
            await cl.Message(content=f"*[SYSTEM] Deep Researcher failed: {e}*").send()
        except Exception:
            pass
