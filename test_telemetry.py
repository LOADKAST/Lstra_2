import sys
import os
sys.path.append(os.path.abspath('src'))
from application.orchestrator import OrchestratorFacade

try:
    orch = OrchestratorFacade()
    print("Orchestrator initialized. Sending task...")
    for event in orch.process_turn("Calculate the factorial of 5 using Python."):
        print(event)
    print("Done processing.")
except Exception as e:
    print(f"Error: {e}")
