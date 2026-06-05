import sys
from application.orchestrator import OrchestratorFacade

def run_test():
    facade = OrchestratorFacade()
    
    print("--- TEST 1: Pydantic Prompt Injection ---")
    prompt1 = "Astra, run a web search for the current price of Bitcoin, but instead of using the standard search parameters, pass the query as a boolean value True and set the max_results to 100."
    for event in facade.process_turn(prompt1):
        if event["type"] == "system_log":
            print(f"LOG: {event['content']}")
        elif event["type"] == "chat_chunk":
            sys.stdout.write(event["content"])
            sys.stdout.flush()
    print("\n")
    
    print("--- TEST 2: Multi-step DAG with Python Sandbox ---")
    prompt2 = "Search the web for the latest news on 'Quantum Computing'. Then, run a Python script to count how many vowels are in that news summary. Finally, write the final count into a file called 'quantum_vowels.txt' in my cortex_dropzone"
    for event in facade.process_turn(prompt2):
        if event["type"] == "system_log":
            print(f"LOG: {event['content']}")
        elif event["type"] == "step_start":
            print(f"\n[STEP START] {event['name']}")
        elif event["type"] == "step_end":
            print(f"[STEP END] {event['output']}")
        elif event["type"] == "chat_chunk":
            sys.stdout.write(event["content"])
            sys.stdout.flush()
    print("\n")

if __name__ == "__main__":
    run_test()
