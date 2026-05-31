import importlib.util
from pathlib import Path
from typing import Any, Dict, Protocol, runtime_checkable


@runtime_checkable
class _GameEngineContract(Protocol):
    def generate_quiz_round(
        self,
        topic: str,
        difficulty: str = "normal",
        personality: str = "",
    ) -> str:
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
    topic = str(payload.get("topic", "general")).strip() or "general"
    difficulty = str(payload.get("difficulty", "normal")).strip() or "normal"
    personality = str(payload.get("personality", payload.get("tone", ""))).strip()

    try:
        module = _load_game_engine()
    except (OSError, ImportError, FileNotFoundError) as exc:
        return f"[ERROR] Could not load game engine: {exc}"

    if not isinstance(module, _GameEngineContract):
        return "[ERROR] game_engine.generate_quiz_round is not callable."

    try:
        return str(
            module.generate_quiz_round(
                topic,
                difficulty=difficulty,
                personality=personality,
            )
        )
    except (TypeError, ValueError, RuntimeError, OSError) as exc:
        return f"[ERROR] gen_quiz execution failed: {exc}"
