import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List


WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = WORKSPACE_ROOT / "data"
TODO_STATE_PATH = DATA_DIR / "todo_list.json"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = Path(f"{path}.tmp")
    temp_path.write_text(text, encoding="utf-8")
    os.replace(temp_path, path)


def _ensure_store() -> None:
    if not TODO_STATE_PATH.exists():
        _atomic_write_text(TODO_STATE_PATH, "[]")


def load_todos() -> List[Dict[str, Any]]:
    _ensure_store()
    try:
        payload = json.loads(TODO_STATE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        payload = []

    if not isinstance(payload, list):
        return []

    todos: List[Dict[str, Any]] = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        task_text = str(item.get("task", "")).strip()
        if not task_text:
            continue
        todo = {
            "id": str(item.get("id", "")).strip(),
            "task": task_text,
            "status": str(item.get("status", "pending")).strip().lower() or "pending",
            "created_at": str(item.get("created_at", "")).strip() or _utc_now_iso(),
        }
        if "completed_at" in item:
            todo["completed_at"] = str(item.get("completed_at", "")).strip()
        todos.append(todo)

    return todos


def save_todos(todos: List[Dict[str, Any]]) -> None:
    safe_todos = todos if isinstance(todos, list) else []
    _atomic_write_text(
        TODO_STATE_PATH,
        json.dumps(safe_todos, ensure_ascii=False, indent=2, sort_keys=True),
    )


def add_task(description: str) -> str:
    task_text = (description or "").strip()
    if not task_text:
        return "Error: Task description cannot be empty."

    todos = load_todos()
    task_id = str(uuid.uuid4())[:6]
    todos.append(
        {
            "id": task_id,
            "task": task_text,
            "status": "pending",
            "created_at": _utc_now_iso(),
        }
    )
    save_todos(todos)
    return f"Task added: '{task_text}' (ID: {task_id})"


def list_tasks() -> str:
    todos = [item for item in load_todos() if str(item.get("status", "")).lower() == "pending"]
    if not todos:
        return "Your to-do list is currently empty!"

    lines = ["📋 Active Tasks:"]
    for task in todos:
        lines.append(f" - [{task.get('id', '??????')}] {task.get('task', '(untitled)')}")
    return "\n".join(lines)


def complete_task(task_id: str) -> str:
    needle = (task_id or "").strip()
    if not needle:
        return "Error: Provide a task ID or exact task name."

    todos = load_todos()
    lowered_needle = needle.lower()

    for task in todos:
        task_name = str(task.get("task", "")).strip()
        task_key = str(task.get("id", "")).strip()
        status = str(task.get("status", "pending")).strip().lower() or "pending"

        if not task_name:
            continue

        if task_key == needle or task_name.lower() == lowered_needle:
            if status == "completed":
                return f"Task already completed: '{task_name}'"

            task["status"] = "completed"
            task["completed_at"] = _utc_now_iso()
            save_todos(todos)
            return f"Task completed: '{task_name}'"

    return f"Could not find an active task matching '{needle}'."
