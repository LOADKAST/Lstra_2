import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Enforce explicit stdout/stderr UTF-8 encoding on Windows to prevent UnicodeEncodeError
if sys.platform.startswith("win"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except AttributeError:
        pass

# Enforce explicit workspace root inside sys.path
WORKSPACE_ROOT = str(Path(__file__).parent.resolve())
src_path = os.path.join(WORKSPACE_ROOT, "src")
if src_path not in sys.path:
    sys.path.insert(0, src_path)

load_dotenv()

import atexit
import subprocess
import time
import threading
import asyncio
from infrastructure.cortex_db import CortexGraphDB
from application.ingestion.harvest_coordinator import HarvestCoordinator

LLM_PROCESS = None

def start_llm_server():
    global LLM_PROCESS
    print("[SYSTEM] Starting local LLM server...")
    server_cmd = [
        os.path.join(WORKSPACE_ROOT, "tools", "llama.cpp", "llama-server.exe"),
        "-m", os.path.join(WORKSPACE_ROOT, "Models", "Qwen3.5-9B-GGUF", "Qwen3.5-9B-Q4_K_M.gguf"),
        "--mmproj", os.path.join(WORKSPACE_ROOT, "Models", "Qwen3.5-9B-GGUF", "mmproj-Qwen3.5-9B-BF16.gguf"),
        "-ngl", "99",
        "-c", "44576",
        "--port", "8080",
        "--host", "127.0.0.1"
    ]
    try:
        # Hide the server output so it doesn't clutter the CLI
        LLM_PROCESS = subprocess.Popen(
            server_cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            cwd=WORKSPACE_ROOT
        )
        # Give the server a few seconds to initialize
        time.sleep(3)
        print("[SYSTEM] Local LLM server started successfully.")
    except Exception as e:
        print(f"[SYSTEM ERROR] Could not start local LLM server: {e}")

def stop_llm_server():
    global LLM_PROCESS
    if LLM_PROCESS:
        print("\n[SYSTEM] Stopping local LLM server...")
        LLM_PROCESS.terminate()
        LLM_PROCESS.wait(timeout=5)
        print("[SYSTEM] Local LLM server stopped.")

atexit.register(stop_llm_server)

def start_background_daemons(db_instance: CortexGraphDB):
    print("[SYSTEM] Igniting rolling background daemons...")
    
    # 1. Harvest Coordinator
    coordinator = HarvestCoordinator(db_instance)
    def _run_async_event_loop():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(coordinator.start_daemon(interval_hours=4))
    bg_thread = threading.Thread(target=_run_async_event_loop, daemon=True, name="AstraDaemons")
    bg_thread.start()
    print("[SYSTEM] HarvestCoordinator successfully wired to background thread.")
    
    # 2. Hippocampus Daemon
    from application.ingestion.hippocampus import HippocampusDaemon
    hippo = HippocampusDaemon()
    hippo.start_background_loop(interval_hours=12)
    
    # 3. WebWatcher Daemon
    from infrastructure.web_watcher import WebWatcherDaemon
    watcher = WebWatcherDaemon(db_instance)
    watcher.start_background_loop(interval_hours=6)

def bootstrap():
    """Initializes infrastructure and transfers control to presentation boundary."""
    from presentation.cli_loop import run_interactive_loop
    from presentation.visualizer_server import start_visualizer
    
    start_llm_server()
    
    db = CortexGraphDB()
    start_background_daemons(db)
    
    # 3. Start Cortex Visualizer
    start_visualizer(db, port=8081)
    
    print("[SYSTEM] Initializing Astra_2 Onion Architecture Framework...")
    try:
        # --- PHASE 2 PATCH: Pass Master DB Thread Handle ---
        run_interactive_loop(db)
    except KeyboardInterrupt:
        print("\n[SYSTEM] Safe shutdown initiated. Goodbye.")
        sys.exit(0)

if __name__ == "__main__":
    bootstrap()
