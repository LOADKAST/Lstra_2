from typing import Any, Dict

def run(args: Dict[str, Any]) -> str:
    query = str(args.get("query", "")).strip()
    if not query:
        return "Error: missing query"
    
    try:
        from src.infrastructure.cortex_db import CortexGraphDB
        db = CortexGraphDB()
        return db.query_cortex(query)
    except Exception as exc:
        return f"[ERROR] Cortex wrapper failed: {exc}"
