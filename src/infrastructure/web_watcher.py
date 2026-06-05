import time
import json
from queue import Queue
from pathlib import Path
from infrastructure.cortex_db import CortexGraphDB
from engines.web_engine import WebEngine
from infrastructure.llm_client import client, OpenAIError, OPENAI_TIMEOUT_SECONDS

# Global thread-safe queue for proactive CLI interruptions
CLI_QUEUE = Queue()

class WebWatcherDaemon:
    """
    Background daemon that samples top nodes from the Cortex DB,
    searches the web for breaking news on those topics, and pushes
    proactive alerts to the CLI if the news is deemed critical by the LLM.
    """
    def __init__(self, cortex_db: CortexGraphDB):
        self.cortex_db = cortex_db
        self.web_engine = WebEngine()

    def run_watcher_cycle(self):
        # Get top 3 nodes from Cortex
        top_nodes = []
        with self.cortex_db._lock:
            # Sort nodes by frequency (descending)
            sorted_nodes = sorted(
                self.cortex_db.graph.nodes(data=True),
                key=lambda x: x[1].get('frequency', 0),
                reverse=True
            )
            top_nodes = [node[0] for node in sorted_nodes[:3]]
            
        if not top_nodes:
            return

        print(f"[WEB WATCHER] Scanning horizon for Cortex topics: {', '.join(top_nodes)}")
        
        for topic in top_nodes:
            try:
                # Perform a silent web search
                search_query = f"{topic} breaking news updates"
                web_results = self.web_engine.perform_web_search(search_query, max_results=3)
                
                if "No grounded results" in web_results:
                    continue
                    
                system_prompt = (
                    "You are Astra's Autonomic Web Watcher. You scan raw web search results on topics the user cares about. "
                    "Analyze the provided search results. If there is CRITICAL BREAKING NEWS (e.g., severe security vulnerabilities, "
                    "major software releases, or catastrophic events) related to the topic, output a short, urgent 1-2 sentence "
                    "alert starting with 'Commander, I detected a critical update regarding [topic]...'. "
                    "If the news is trivial, generic, or not breaking, output exactly: TRIVIAL"
                )
                
                from infrastructure.cognitive_lock import acquire_llm_lock, release_llm_lock
                acquire_llm_lock(blocking=True)
                try:
                    response = client.chat.completions.create(
                        model="local-model",
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": f"Topic: {topic}\nWeb Results:\n{web_results}"},
                        ],
                        temperature=0.1,
                        max_tokens=200,
                        timeout=OPENAI_TIMEOUT_SECONDS,
                    )
                    content = response.choices[0].message.content or ""
                finally:
                    release_llm_lock()
                content = content.strip()
                
                if content and "TRIVIAL" not in content and "Commander," in content:
                    # We found critical news! Push it to the UI queue.
                    CLI_QUEUE.put(content)
                    print(f"[WEB WATCHER] Critical alert queued for topic: {topic}")
                    # Only alert on one topic per cycle to avoid spam
                    break
                    
            except Exception as e:
                print(f"[WEB WATCHER ERROR] {e}")

    def start_background_loop(self, interval_hours: int = 6):
        import threading
        def _loop():
            # Initial offset to prevent all daemons from spiking LLM at exactly T=0
            time.sleep(60) 
            while True:
                self.run_watcher_cycle()
                time.sleep(interval_hours * 3600)
                
        thread = threading.Thread(target=_loop, daemon=True, name="WebWatcher")
        thread.start()
        print(f"[SYSTEM] WebWatcher Daemon started. Polling cycle: {interval_hours}h")
