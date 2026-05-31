import importlib.util
from pathlib import Path
from typing import Any, Dict, Protocol, runtime_checkable


@runtime_checkable
class _GameEngineContract(Protocol):
    def game_status(self) -> str:
        ...

    def submit_answer(self, answer: str) -> str:
        ...

    def set_difficulty(self, level: str) -> str:
        ...

    def reset_game(self) -> str:
        ...

    def end_game(self) -> str:
        ...

    def generate_quiz_round(
        self,
        topic: str,
        difficulty: str = "normal",
        personality: str = "",
    ) -> str:
        ...

    def set_personality(self, style: str) -> str:
        ...

    def set_personality_mode(self, mode: str, weights: Any = None) -> str:
        ...

    def set_personality_weights(self, weights: Dict[str, Any]) -> str:
        ...

    def list_personalities(self) -> str:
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
    action = str(payload.get("action", "status")).strip().lower() or "status"

    try:
        module = _load_game_engine()
    except (OSError, ImportError, FileNotFoundError) as exc:
        return f"[ERROR] Could not load game engine: {exc}"

    if not isinstance(module, _GameEngineContract):
        return "[ERROR] game_engine contract is incomplete."

    try:
        if action in {"status", "state"}:
            return str(module.game_status())

        if action in {"answer", "submit"}:
            answer = str(payload.get("answer", "")).strip()
            if not answer:
                return "Error: Provide an answer (example: {'action': 'answer', 'answer': 'B'})."
            return str(module.submit_answer(answer))

        if action in {"difficulty", "set_difficulty"}:
            level = str(payload.get("level", payload.get("difficulty", "normal"))).strip() or "normal"
            return str(module.set_difficulty(level))

        if action in {"reset", "new"}:
            return str(module.reset_game())

        if action in {"end", "stop", "quit", "off"}:
            return str(module.end_game())

        if action in {"personality", "tone", "set_personality"}:
            style = str(payload.get("personality", payload.get("tone", payload.get("style", "")))).strip()
            if not style:
                return "Error: Provide personality style (e.g., {'action':'personality','personality':'game_show_host'})."
            return str(module.set_personality(style))

        if action in {"random_personality", "random_mode", "dynamic_personality", "dynamic"}:
            weights = payload.get("weights")
            return str(module.set_personality_mode("random_weighted", weights=weights))

        if action in {"personality_mode", "mode"}:
            mode = str(payload.get("mode", "fixed")).strip() or "fixed"
            weights = payload.get("weights")
            return str(module.set_personality_mode(mode, weights=weights))

        if action in {"personality_weights", "weights", "set_weights"}:
            weights = payload.get("weights")
            if not isinstance(weights, dict) or not weights:
                return "Error: Provide non-empty weights map for personalities."
            return str(module.set_personality_weights(weights))

        if action in {"list_personalities", "tones", "voices"}:
            return str(module.list_personalities())

        if action in {"start", "quiz"}:
            topic = str(payload.get("topic", "general")).strip() or "general"
            difficulty = str(payload.get("difficulty", "normal")).strip() or "normal"
            personality = str(payload.get("personality", payload.get("tone", ""))).strip()
            return str(
                module.generate_quiz_round(
                    topic,
                    difficulty=difficulty,
                    personality=personality,
                )
            )

        return (
            "Usage: /run_skill game_loop {\"action\":\"status|answer|difficulty|personality|random_personality|personality_mode|personality_weights|list_personalities|reset|end|start\", ...}"
        )
    except (TypeError, ValueError, RuntimeError, OSError) as exc:
        return f"[ERROR] game_loop execution failed: {exc}"
