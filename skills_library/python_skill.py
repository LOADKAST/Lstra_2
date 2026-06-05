from typing import Any, Dict

def run(args: Dict[str, Any]) -> str:
    code = str(args.get("code", "")).strip()
    if not code:
        return "Error: missing code"
    
    try:
        from src.application.intent_router import run_python_tool
        return run_python_tool(code)
    except Exception as exc:
        return f"[ERROR] Python wrapper failed: {exc}"
