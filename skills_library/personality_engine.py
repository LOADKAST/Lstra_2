import importlib.util
from pathlib import Path
from typing import Any, Dict, Protocol, runtime_checkable


@runtime_checkable
class _GameEngineContract(Protocol):
    def set_personality(self, style: str) -> str:
        ...

    def set_personality_mode(self, mode: str, weights: Any = None) -> str:
        ...

    def set_personality_weights(self, weights: Dict[str, Any]) -> str:
        ...

    def list_personalities(self) -> str:
        ...

    def game_status(self) -> str:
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
    action = str(payload.get("action", "set")).strip().lower() or "set"

    try:
        module = _load_game_engine()
    except (OSError, ImportError, FileNotFoundError) as exc:
        return f"[ERROR] Could not load game engine: {exc}"

    if not isinstance(module, _GameEngineContract):
        return "[ERROR] game_engine personality methods are not callable."

    try:
        if action in {"list", "options", "show"}:
            return str(module.list_personalities())

        if action in {"status", "state"}:
            return str(module.game_status())

        if action in {"random", "random_mode", "dynamic"}:
            weights = payload.get("weights")
            return str(module.set_personality_mode("random_weighted", weights=weights))

        if action in {"mode", "set_mode"}:
            mode = str(payload.get("mode", "fixed")).strip() or "fixed"
            weights = payload.get("weights")
            return str(module.set_personality_mode(mode, weights=weights))

        if action in {"weights", "set_weights"}:
            weights = payload.get("weights")
            if not isinstance(weights, dict) or not weights:
                return "Error: Provide non-empty weights, e.g. {'action':'weights','weights':{'game_show_host':0.7,'supportive_coach':0.2,'grumpy_professor':0.1}}."
            return str(module.set_personality_weights(weights))

        style = str(
            payload.get("personality", payload.get("tone", payload.get("style", "")))
        ).strip()
        if not style:
            return (
                "Usage: /run_skill personality_engine {\"action\":\"set|list|status|random|mode|weights\", "
                "\"personality\":\"supportive_coach|grumpy_professor|game_show_host\"}"
            )

        return str(module.set_personality(style))
    except (TypeError, ValueError, RuntimeError, OSError) as exc:
        return f"[ERROR] personality_engine execution failed: {exc}"
