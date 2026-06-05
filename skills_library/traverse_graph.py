from typing import Any, Dict

def run(args: Dict[str, Any]) -> str:
    topic = str(args.get("topic", "")).strip()
    if not topic:
        return "Error: missing topic"
    
    try:
        from src.infrastructure.cortex_db import CortexGraphDB
        db = CortexGraphDB()
        return db.query_cortex(topic)
    except Exception as exc:
        return f"[ERROR] Graph traversal failed: {exc}"
