from typing import Any, Dict

def run(args: Dict[str, Any]) -> str:
    query = str(args.get("query", "")).strip()
    if not query:
        return "Error: missing query"
    
    try:
        from src.application.intent_router import perform_web_search
        return perform_web_search(query, max_results=args.get("max_results", 3))
    except Exception as exc:
        return f"[ERROR] Web search wrapper failed: {exc}"
