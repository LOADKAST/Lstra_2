import importlib.util
from pathlib import Path
from typing import Any, Dict, Protocol, runtime_checkable


@runtime_checkable
class _TodoEngineContract(Protocol):
    def add_task(self, description: str) -> str:
        ...

    def list_tasks(self) -> str:
        ...

    def complete_task(self, task_id: str) -> str:
        ...


def _load_todo_engine():
    project_root = Path(__file__).resolve().parent.parent
    module_path = project_root / "src" / "engines" / "todo_engine.py"
    if not module_path.exists():
        raise FileNotFoundError(f"todo_engine.py not found at: {module_path}")

    spec = importlib.util.spec_from_file_location("todo_engine_runtime", module_path)
    if spec is None or spec.loader is None:
        raise ImportError("Unable to load todo_engine module spec.")

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(args: Dict[str, Any]) -> str:
    payload = args or {}
    action = str(payload.get("action", "list")).strip().lower() or "list"

    try:
        module = _load_todo_engine()
    except (OSError, ImportError, FileNotFoundError) as exc:
        return f"[ERROR] Could not load todo engine: {exc}"

    if not isinstance(module, _TodoEngineContract):
        return "[ERROR] todo_engine contract is incomplete."

    try:
        if action in {"add", "create", "new"}:
            task = str(payload.get("task", payload.get("description", ""))).strip()
            if not task:
                return "Error: Please provide a 'task' description to add."
            return str(module.add_task(task))

        if action in {"complete", "done", "finish"}:
            task_id = str(payload.get("id", payload.get("task", ""))).strip()
            if not task_id:
                return "Error: Please provide a task 'id' or exact 'task' name to complete."
            return str(module.complete_task(task_id))

        if action in {"list", "show", "status"}:
            return str(module.list_tasks())

        return (
            "Usage: /run_skill task_manager "
            "{\"action\":\"list|add|complete\",\"task\":\"...\",\"id\":\"...\"}"
        )
    except (TypeError, ValueError, RuntimeError, OSError) as exc:
        return f"[ERROR] task_manager execution failed: {exc}"
