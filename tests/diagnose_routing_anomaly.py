import sys
from pathlib import Path
from typing import Dict, Any

# Ensure local imports are resolved correctly
sys.path.append(str(Path(__file__).resolve().parent.parent / "src"))

try:
    from application.intent_router import INTENT_THRESHOLDS
except ImportError:
    INTENT_THRESHOLDS = {}

from engines.web_engine import WebEngine

def run_telemetry_diagnostic():
    print("=== ASTRA_2 COGNITIVE ROUTING DIAGNOSTIC ===")
    
    test_prompt = "Give me a stock briefing today stocks"
    print(f"Target Prompt: '{test_prompt}'\n")

    # 1. Inspect Router Matching & Thresholds
    print("[1/3] Evaluating Intent Router Triggers...")
    
    # Simulate internal token matching or keyword lookups
    tokens = test_prompt.lower().split()
    print(f"Tokenized Input: {tokens}")
    
    # In Astra_2, the intent router doesn't have a SemanticRouter class directly,
    # but relies on the LLM and rule-based phrases in intent_router.py.
    # We will import the actual phrases module if possible, or simulate them based on our previous patch.
    try:
        from application.intent_router import execute_dag_phrases
        dag_triggers = execute_dag_phrases
    except ImportError:
        dag_triggers = [
            "intelligence brief", "financial audit", "run workflow", "execute workflow",
            "multi-step pipeline", "daily summary", "daily rundown", "morning brief",
            "morning_brief", "market update", "stock briefing", "dag"
        ]
    
    # We also check for phrases instead of just exact single tokens
    test_prompt_lower = test_prompt.lower()
    matched_dag_phrases = [phrase for phrase in dag_triggers if phrase in test_prompt_lower]
    
    print(f"Configured DAG Phrases: {dag_triggers}")
    print(f"Matched DAG Phrases: {matched_dag_phrases}")
    
    # Evaluate configured thresholds
    print(f"Registered Intent Thresholds: {INTENT_THRESHOLDS}")

    # 2. Inspect Query Construction Mechanics
    print("\n[2/3] Evaluating Web Query Normalization...")
    web_engine = WebEngine()
    
    # Simulate string formatting inside perform_web_search
    # Check if the engine strips structural noise ("give me a", "today stocks")
    normalized_query = test_prompt
    if hasattr(web_engine, "_normalize_search_query"):
        normalized_query = web_engine._normalize_search_query(test_prompt)
    elif hasattr(web_engine, "_normalize_query"):
        normalized_query = web_engine._normalize_query(test_prompt)
    
    print(f"Raw Search Query String Passed to API: '{normalized_query}'")
    if "app" in normalized_query or "store" in normalized_query:
        print("ALERT: Query formatting is susceptible to literal SEO traps.")

    # 3. Assess Failure Mode
    print("\n[3/3] Diagnostic Conclusion:")
    if not matched_dag_phrases and "briefing" in test_prompt_lower:
        print("CRITICAL GAP IDENTIFIED: The keyword 'briefing' is missing from the DAG intent token dictionary (or not properly combined).")
        print("CONSEQUENCE: System defaults to 'casual_chat' fallback with a weak confidence floor (0.5).")
    elif matched_dag_phrases:
        print(f"Intent matched phrases {matched_dag_phrases}, but sub-threshold matching logic might have failed or the previous log showed a state before the patch.")
    else:
        print("Intent matched, but sub-threshold matching logic failed.")

if __name__ == "__main__":
    run_telemetry_diagnostic()
