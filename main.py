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

LLM_PROCESS = None

def start_llm_server():
    global LLM_PROCESS
    print("[SYSTEM] Starting local LLM server...")
    server_cmd = [
        os.path.join(WORKSPACE_ROOT, "tools", "llama.cpp", "llama-server.exe"),
        "-m", os.path.join(WORKSPACE_ROOT, "Models", "Qwen3.5-9B-GGUF", "Qwen3.5-9B-Q4_K_M.gguf"),
        "--mmproj", os.path.join(WORKSPACE_ROOT, "Models", "Qwen3.5-9B-GGUF", "mmproj-Qwen3.5-9B-BF16.gguf"),
        "-ngl", "99",
        "-c", "8192",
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

def bootstrap():
    """Initializes infrastructure and transfers control to presentation boundary."""
    from presentation.cli_loop import run_interactive_loop
    
    start_llm_server()
    print("[SYSTEM] Initializing Astra_2 Onion Architecture Framework...")
    try:
        run_interactive_loop()
    except KeyboardInterrupt:
        print("\n[SYSTEM] Safe shutdown initiated. Goodbye.")
        sys.exit(0)

if __name__ == "__main__":
    bootstrap()
