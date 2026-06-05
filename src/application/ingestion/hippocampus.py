import os
import json
import time
import shutil
from pathlib import Path
from infrastructure.llm_client import client, OpenAIError, OPENAI_TIMEOUT_SECONDS

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent.parent
ARCHIVE_DIR = WORKSPACE_ROOT / "data" / "cortex_archive"
DROPZONE_DIR = WORKSPACE_ROOT / "data" / "cortex_dropzone"
CONSOLIDATED_DIR = ARCHIVE_DIR / "consolidated"

class HippocampusDaemon:
    """
    Background daemon that periodically scans the cortex_archive for raw transcripts,
    uses the LLM to extract long-term core memories and preferences, and drops them
    back into the cortex_dropzone as high-density Core Memory files.
    """
    def __init__(self):
        CONSOLIDATED_DIR.mkdir(parents=True, exist_ok=True)
        DROPZONE_DIR.mkdir(parents=True, exist_ok=True)
        
    def _read_unconsolidated_transcripts(self):
        transcripts = []
        # Get all .txt files in cortex_archive that aren't in the consolidated folder
        for file_path in ARCHIVE_DIR.glob("*.txt"):
            if file_path.is_file():
                try:
                    text = file_path.read_text(encoding="utf-8")
                    if text.strip():
                        transcripts.append((file_path, text))
                except OSError:
                    pass
        return transcripts

    def run_consolidation_cycle(self):
        transcripts = self._read_unconsolidated_transcripts()
        if not transcripts:
            return

        print(f"[HIPPOCAMPUS] Waking up. Consolidating {len(transcripts)} recent transcripts into Core Memory...")
        
        # Combine transcript texts (up to a reasonable limit)
        combined_text = ""
        for _, text in transcripts:
            combined_text += text + "\n---\n"
            
        # Truncate if too massive (e.g. max 15000 chars for local model context)
        if len(combined_text) > 15000:
            combined_text = combined_text[-15000:]

        system_prompt = (
            "You are the Hippocampus Memory Consolidator for the Astra AI Framework. "
            "Your job is to read raw chat transcripts and extract only the most important long-term core memories. "
            "Focus strictly on: user preferences, ongoing project goals, structural constraints (e.g., VRAM limits), "
            "and permanent facts about the user or their environment. "
            "Ignore trivial chatter or temporary troubleshooting steps. "
            "Write your extraction as a dense, high-signal summary of bullet points. "
            "If nothing permanent or important is found, output exactly: NO_NEW_CORE_MEMORIES"
        )
        
        user_prompt = f"Raw Transcripts:\n{combined_text}"
        
        try:
            from infrastructure.cognitive_lock import acquire_llm_lock, release_llm_lock
            acquire_llm_lock(blocking=True)
            try:
                response = client.chat.completions.create(
                    model="local-model",
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    temperature=0.3,
                    max_tokens=1000,
                    timeout=OPENAI_TIMEOUT_SECONDS,
                )
                content = response.choices[0].message.content or ""
            finally:
                release_llm_lock()
        except Exception as e:
            print(f"[HIPPOCAMPUS ERROR] Failed to consolidate memory: {e}")
            return
            
        content = content.strip()
        if content and "NO_NEW_CORE_MEMORIES" not in content:
            # Drop the extracted memory into the dropzone for ingestion
            timestamp = int(time.time())
            memory_filename = DROPZONE_DIR / f"core_memory_consolidation_{timestamp}.md"
            header = f"# ASTRA CORE MEMORY CONSOLIDATION\nTimestamp: {timestamp}\n\n"
            memory_filename.write_text(header + content, encoding="utf-8")
            print(f"[HIPPOCAMPUS] Consolidated insights saved to {memory_filename.name}")
        else:
            print("[HIPPOCAMPUS] No new long-term memories identified. Sleep cycle complete.")
            
        # Move processed transcripts to consolidated folder
        for file_path, _ in transcripts:
            try:
                shutil.move(str(file_path), str(CONSOLIDATED_DIR / file_path.name))
            except OSError:
                pass
                
    def start_background_loop(self, interval_hours: int = 12):
        import threading
        def _loop():
            while True:
                time.sleep(interval_hours * 3600)
                self.run_consolidation_cycle()
                
        thread = threading.Thread(target=_loop, daemon=True, name="Hippocampus")
        thread.start()
        print(f"[SYSTEM] Hippocampus Daemon started. Consolidation cycle: {interval_hours}h")
