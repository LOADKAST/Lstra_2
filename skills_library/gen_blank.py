import importlib.util
from pathlib import Path
from typing import Any, Dict, Protocol, runtime_checkable


@runtime_checkable
class _GameEngineContract(Protocol):
    def generate_blank_round(self, sentence: str) -> str:
        ...


def _load_game_engine():
    project_root = Path(__file__).resolve().parent.parent
    module_path = project_root / "src" / "engines" / "game_engine.py"
    if not module_path.exists():
        raise FileNotFoundError(f"game_engine.py not found at: {module_path}")

    spec = importlib.util.spec_from_file_location("game_engine_runtime", module_path)
    if spec is None or spec.loader is None:
        raise ImportError("Unable to load game_engine module spec.")

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(args: Dict[str, Any]) -> str:
    payload = args or {}
    sentence = str(payload.get("sentence", payload.get("text", ""))).strip()
    if not sentence:
        return "Error: 'sentence' argument is required (example: {'sentence': 'Learning psychology improves empathy.'})."

    try:
        module = _load_game_engine()
    except (OSError, ImportError, FileNotFoundError) as exc:
        return f"[ERROR] Could not load game engine: {exc}"

    if not isinstance(module, _GameEngineContract):
        return "[ERROR] game_engine.generate_blank_round is not callable."

    try:
        return str(module.generate_blank_round(sentence))
    except (TypeError, ValueError, RuntimeError, OSError) as exc:
        return f"[ERROR] gen_blank execution failed: {exc}"
