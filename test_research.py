import os
import sys
from pathlib import Path

# Ensure workspace root and src directory are in sys.path
WORKSPACE_ROOT = str(Path(__file__).parent.resolve())
SRC_PATH = os.path.join(WORKSPACE_ROOT, "src")
if SRC_PATH not in sys.path:
    sys.path.insert(0, SRC_PATH)
if WORKSPACE_ROOT not in sys.path:
    sys.path.insert(0, WORKSPACE_ROOT)

import asyncio
from domain.memory import MemoryManager
from infrastructure.cortex_db import CortexGraphDB
from application.background_worker import spawn_deep_research

async def main():
    m = MemoryManager()
    c = CortexGraphDB()
    print("Spawning deep researcher...")
    await spawn_deep_research('the economic impact of solid-state batteries on the global EV market by 2030', m, c)
    print("Done!")

if __name__ == "__main__":
    asyncio.run(main())
