import importlib.util
from pathlib import Path
from typing import Any, Dict, Protocol, runtime_checkable


@runtime_checkable
class _NewsModuleContract(Protocol):
    def fetch_top_news(self, topic: str, max_results: int = 3) -> str:
        ...


def _load_news_module():
    project_root = Path(__file__).resolve().parent.parent
    module_path = project_root / "src" / "engines" / "news_engine.py"
    if not module_path.exists():
        raise FileNotFoundError(f"news_engine.py not found at: {module_path}")

    spec = importlib.util.spec_from_file_location("news_engine_runtime", module_path)
    if spec is None or spec.loader is None:
        raise ImportError("Unable to load news_engine module spec.")

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(args: Dict[str, Any]):
    payload = args or {}

    topic = str(payload.get("topic", "world")).strip() or "world"

    raw_max = payload.get("max_results", 3)
    try:
        max_results = int(raw_max)
    except (TypeError, ValueError):
        max_results = 3
    max_results = max(1, min(max_results, 10))

    try:
        module = _load_news_module()
    except (OSError, ImportError, FileNotFoundError) as exc:
        return f"[ERROR] Failed to load news engine: {exc}"

    if not isinstance(module, _NewsModuleContract):
        return "[ERROR] news_engine.fetch_top_news is not callable."

    try:
        return str(module.fetch_top_news(topic, max_results=max_results))
    except (TypeError, ValueError, RuntimeError, OSError) as exc:
        return f"[ERROR] live_news execution failed: {exc}"
