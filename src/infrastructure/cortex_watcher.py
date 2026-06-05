import time
import threading
import json
from pathlib import Path
from infrastructure.cortex_db import CortexGraphDB

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
DROPZONE_PATH = WORKSPACE_ROOT / "data" / "cortex_dropzone"

class CortexWatcher:
    def __init__(self, cortex_db: CortexGraphDB, poll_interval: int = 3600):
        self.cortex_db = cortex_db
        self.poll_interval = poll_interval
        self._stop_event = threading.Event()
        self._thread = None
        DROPZONE_PATH.mkdir(parents=True, exist_ok=True)

    def start(self):
        if self._thread is None or not self._thread.is_alive():
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._watch_loop, daemon=True, name="CortexWatcher")
            self._thread.start()
            print(f"[CORTEX WATCHER] Started polling {DROPZONE_PATH} every {self.poll_interval}s.")

    def stop(self):
        if self._thread and self._thread.is_alive():
            self._stop_event.set()
            self._thread.join()
            print("[CORTEX WATCHER] Stopped.")

    def _watch_loop(self):
        while not self._stop_event.is_set():
            try:
                from infrastructure.cognitive_lock import is_llm_busy
                if not is_llm_busy():
                    self.cortex_db.ingest_dropzone(str(DROPZONE_PATH))
            except Exception as e:
                print(f"[CORTEX WATCHER] Error during ingestion: {e}")
            self._stop_event.wait(self.poll_interval)
