import json
import random
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = WORKSPACE_ROOT / "data"
GAME_STATE_PATH = DATA_DIR / "game_state.json"

QUIZ_BANK: Dict[str, List[Dict[str, Any]]] = {
    "psychology": [
        {
            "question": "What is psychology primarily the scientific study of?",
            "options": [
                "A) Celestial mechanics",
                "B) Mind and behavior",
                "C) Chemical reactions",
                "D) Ocean currents",
            ],
            "answer": "B",
            "explanation": "Psychology studies mind, cognition, emotion, and behavior.",
        },
        {
            "question": "Which term describes a method where behavior is shaped through rewards and consequences?",
            "options": [
                "A) Operant conditioning",
                "B) Plate tectonics",
                "C) Oxidation",
                "D) Natural selection",
            ],
            "answer": "A",
            "explanation": "Operant conditioning (Skinner) uses reinforcement and consequences.",
        },
    ],
    "history": [
        {
            "question": "Which civilization is widely credited with building the pyramids at Giza?",
            "options": [
                "A) Ancient Egyptians",
                "B) Romans",
                "C) Vikings",
                "D) Mayans",
            ],
            "answer": "A",
            "explanation": "The pyramids at Giza were built in Ancient Egypt.",
        }
    ],
    "science": [
        {
            "question": "What is the chemical symbol for water?",
            "options": [
                "A) O2",
                "B) H2O",
                "C) CO2",
                "D) NaCl",
            ],
            "answer": "B",
            "explanation": "Water molecules contain two hydrogen atoms and one oxygen atom.",
        }
    ],
}

DEFAULT_PERSONALITY = "supportive_coach"

PERSONALITY_ALIASES = {
    "coach": "supportive_coach",
    "supportive": "supportive_coach",
    "supportive_coach": "supportive_coach",
    "grumpy": "grumpy_professor",
    "professor": "grumpy_professor",
    "grumpy_professor": "grumpy_professor",
    "gameshow": "game_show_host",
    "game_show": "game_show_host",
    "host": "game_show_host",
    "game_show_host": "game_show_host",
}

PERSONALITY_PROFILES: Dict[str, Dict[str, str]] = {
    "supportive_coach": {
        "label": "Supportive Coach",
        "quiz_intro": "💪 Quiz Coach online. You’ve got this!",
        "blank_intro": "🌟 Let’s train your recall with a quick blank challenge.",
        "correct": "✅ Nice work — that was a strong answer!",
        "incorrect": "🧠 Good attempt. Let’s learn from this one and keep momentum.",
        "status_note": "Focus on progress over perfection.",
    },
    "grumpy_professor": {
        "label": "Grumpy Professor",
        "quiz_intro": "📚 Class is in session. Do try not to guess wildly.",
        "blank_intro": "🧐 Fill the blank correctly this time, please.",
        "correct": "✔ Correct. About time.",
        "incorrect": "✖ Incorrect. Review the fundamentals before your next attempt.",
        "status_note": "Academic rigor expected at all times.",
    },
    "game_show_host": {
        "label": "Game Show Host",
        "quiz_intro": "🎤 Welcome back, superstar! Let’s light up the scoreboard!",
        "blank_intro": "✨ It’s Fill-in-the-Blank time — crowd, make some noise!",
        "correct": "🎉 BOOM! That answer is CORRECT!",
        "incorrect": "😅 Oooh, close but no jackpot — next round is yours!",
        "status_note": "High energy, big swings, bigger comebacks.",
    },
}

DEFAULT_PERSONALITY_WEIGHTS: Dict[str, float] = {
    "supportive_coach": 0.45,
    "grumpy_professor": 0.20,
    "game_show_host": 0.35,
}

PERSONALITY_MODE_ALIASES = {
    "fixed": "fixed",
    "static": "fixed",
    "single": "fixed",
    "random": "random_weighted",
    "weighted": "random_weighted",
    "random_weighted": "random_weighted",
    "random_per_round": "random_weighted",
    "dynamic": "random_weighted",
}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = Path(f"{path}.tmp")
    temp_path.write_text(text, encoding="utf-8")
    temp_path.replace(path)


def _default_state() -> Dict[str, Any]:
    return {
        "active": False,
        "mode": "",
        "topic": "",
        "personality": DEFAULT_PERSONALITY,
        "personality_mode": "fixed",
        "personality_weights": dict(DEFAULT_PERSONALITY_WEIGHTS),
        "difficulty": "normal",
        "score": {
            "correct": 0,
            "total": 0,
        },
        "current_round": {},
        "updated_at": _utc_now_iso(),
    }


def load_game_state() -> Dict[str, Any]:
    if not GAME_STATE_PATH.exists():
        state = _default_state()
        _atomic_write_text(GAME_STATE_PATH, json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True))
        return state

    try:
        raw = json.loads(GAME_STATE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        raw = _default_state()

    if not isinstance(raw, dict):
        raw = _default_state()

    score = raw.get("score", {})
    if not isinstance(score, dict):
        score = {}

    return {
        "active": bool(raw.get("active", False)),
        "mode": str(raw.get("mode", "")).strip(),
        "topic": str(raw.get("topic", "")).strip(),
        "personality": _normalize_personality(
            str(raw.get("personality", DEFAULT_PERSONALITY)).strip() or DEFAULT_PERSONALITY
        ),
        "personality_mode": _resolve_personality_mode(
            str(raw.get("personality_mode", "fixed")).strip() or "fixed"
        ),
        "personality_weights": _normalize_personality_weights(raw.get("personality_weights", {})),
        "difficulty": str(raw.get("difficulty", "normal")).strip() or "normal",
        "score": {
            "correct": int(score.get("correct", 0) or 0),
            "total": int(score.get("total", 0) or 0),
        },
        "current_round": raw.get("current_round", {}) if isinstance(raw.get("current_round", {}), dict) else {},
        "updated_at": str(raw.get("updated_at", "")).strip() or _utc_now_iso(),
    }


def save_game_state(state: Dict[str, Any]) -> None:
    payload = dict(state)
    payload["personality"] = _normalize_personality(
        str(payload.get("personality", DEFAULT_PERSONALITY))
    )
    payload["personality_mode"] = _resolve_personality_mode(
        str(payload.get("personality_mode", "fixed"))
    )
    payload["personality_weights"] = _normalize_personality_weights(
        payload.get("personality_weights", {})
    )
    payload["updated_at"] = _utc_now_iso()
    _atomic_write_text(
        GAME_STATE_PATH,
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True),
    )


def _normalize_topic(topic: str) -> str:
    normalized = re.sub(r"\s+", " ", (topic or "").strip().lower())
    return normalized or "general"


def _normalize_personality(style: str) -> str:
    normalized = _normalize_topic(style).replace(" ", "_")
    if normalized in PERSONALITY_PROFILES:
        return normalized
    return PERSONALITY_ALIASES.get(normalized, DEFAULT_PERSONALITY)


def _resolve_personality_profile(personality: str) -> Dict[str, str]:
    key = _normalize_personality(personality)
    return PERSONALITY_PROFILES.get(key, PERSONALITY_PROFILES[DEFAULT_PERSONALITY])


def _resolve_personality_mode(mode: str) -> str:
    normalized = _normalize_topic(mode).replace(" ", "_")
    return PERSONALITY_MODE_ALIASES.get(normalized, "fixed")


def _normalize_personality_weights(raw_weights: Any) -> Dict[str, float]:
    normalized: Dict[str, float] = {}

    if isinstance(raw_weights, dict):
        for raw_key, raw_value in raw_weights.items():
            if not isinstance(raw_key, str):
                continue
            key = _normalize_personality(raw_key)
            try:
                value = float(raw_value)
            except (TypeError, ValueError):
                continue
            if value <= 0:
                continue
            normalized[key] = normalized.get(key, 0.0) + value

    if not normalized:
        normalized = dict(DEFAULT_PERSONALITY_WEIGHTS)

    for key in PERSONALITY_PROFILES:
        normalized.setdefault(key, 0.0)

    total = sum(max(0.0, float(v)) for v in normalized.values())
    if total <= 0.0:
        normalized = dict(DEFAULT_PERSONALITY_WEIGHTS)
        total = sum(normalized.values())

    if total <= 0.0:
        return {key: 1.0 / max(1, len(PERSONALITY_PROFILES)) for key in PERSONALITY_PROFILES}

    return {
        key: max(0.0, float(normalized.get(key, 0.0))) / total
        for key in PERSONALITY_PROFILES
    }


def _pick_personality_for_round(state: Dict[str, Any]) -> str:
    mode = _resolve_personality_mode(str(state.get("personality_mode", "fixed")))
    if mode == "random_weighted":
        weights_map = _normalize_personality_weights(state.get("personality_weights", {}))
        keys = list(weights_map.keys())
        weights = [weights_map[key] for key in keys]
        try:
            return random.choices(keys, weights=weights, k=1)[0]
        except (IndexError, ValueError):
            return DEFAULT_PERSONALITY

    return _normalize_personality(str(state.get("personality", DEFAULT_PERSONALITY)))


def _fallback_quiz(topic: str) -> Dict[str, Any]:
    return {
        "question": f"Which option best describes '{topic}'?",
        "options": [
            "A) A random astronomical event",
            f"B) A concept or domain related to {topic}",
            "C) A chemical formula",
            "D) A programming language keyword",
        ],
        "answer": "B",
        "explanation": f"For this fallback prompt, option B is intentionally correct for topic '{topic}'.",
    }


def _select_quiz_card(topic: str) -> Dict[str, Any]:
    cards = QUIZ_BANK.get(topic)
    if cards:
        return random.choice(cards)
    return _fallback_quiz(topic)


def generate_quiz_round(topic: str, difficulty: str = "normal", personality: str = "") -> str:
    topic_key = _normalize_topic(topic)
    level = _normalize_topic(difficulty)
    card = _select_quiz_card(topic_key)

    state = load_game_state()
    if personality:
        state["personality"] = _normalize_personality(personality)
        state["personality_mode"] = "fixed"

    personality_key = _pick_personality_for_round(state)
    profile = _resolve_personality_profile(personality_key)

    state["active"] = True
    state["mode"] = "quiz"
    state["topic"] = topic_key
    state["personality"] = personality_key
    state["difficulty"] = level
    state["current_round"] = {
        "type": "quiz",
        "prompt": card["question"],
        "expected": str(card["answer"]).strip().upper(),
        "explanation": str(card.get("explanation", "")).strip(),
        "personality": personality_key,
    }
    save_game_state(state)

    options = card.get("options", [])
    option_lines = "\n".join(str(option) for option in options)
    return (
        f"{profile['quiz_intro']}\n"
        f"🎮 Quiz Mode ({topic_key}, difficulty={level}, tone={profile['label']})\n"
        f"Question: {card['question']}\n"
        f"{option_lines}\n\n"
        "Reply with A/B/C/D, or use: /run_skill game_loop {\"action\":\"answer\",\"answer\":\"B\"}"
    )


def generate_blank_round(sentence: str) -> str:
    raw = (sentence or "").strip()
    if not raw:
        return "Error: 'sentence' is required for gen_blank."

    words = re.findall(r"[A-Za-z]{5,}", raw)
    if not words:
        return "Error: Provide a longer sentence with at least one word of 5+ letters."

    target = random.choice(words)
    blanked = raw.replace(target, "____", 1)

    state = load_game_state()
    personality_key = _pick_personality_for_round(state)
    profile = _resolve_personality_profile(personality_key)

    state["active"] = True
    state["mode"] = "fill_blank"
    state["topic"] = "language_game"
    state["personality"] = personality_key
    state["current_round"] = {
        "type": "blank",
        "prompt": blanked,
        "expected": target.lower(),
        "explanation": f"Expected word: {target}",
        "personality": personality_key,
    }
    save_game_state(state)

    return (
        f"{profile['blank_intro']}\n"
        "🎯 Fill-in-the-Blank\n"
        f"Fill in: {blanked}\n\n"
        "Reply with your word, or use: /run_skill game_loop {\"action\":\"answer\",\"answer\":\"your_word\"}"
    )


def _normalize_quiz_answer(answer: str) -> str:
    text = (answer or "").strip().upper()
    if not text:
        return ""
    match = re.search(r"[A-D]", text)
    if match:
        return match.group(0)
    return text


def submit_answer(answer: str) -> str:
    state = load_game_state()
    current_round = state.get("current_round", {})
    if not isinstance(current_round, dict) or not current_round:
        return "No active game round. Start one with /run_skill gen_quiz or /run_skill gen_blank."

    round_personality = str(current_round.get("personality", "")).strip()
    personality_key = _normalize_personality(round_personality or str(state.get("personality", DEFAULT_PERSONALITY)))
    profile = _resolve_personality_profile(personality_key)

    round_type = str(current_round.get("type", "")).strip().lower()
    expected = str(current_round.get("expected", "")).strip()
    if not expected:
        return "Game state is missing expected answer. Start a new round."

    if round_type == "quiz":
        normalized_user = _normalize_quiz_answer(answer)
        normalized_expected = expected.upper()
    else:
        normalized_user = (answer or "").strip().lower()
        normalized_expected = expected.lower()

    is_correct = bool(normalized_user) and normalized_user == normalized_expected

    score = state.get("score", {})
    if not isinstance(score, dict):
        score = {"correct": 0, "total": 0}

    total = int(score.get("total", 0) or 0) + 1
    correct = int(score.get("correct", 0) or 0) + (1 if is_correct else 0)

    state["score"] = {"correct": correct, "total": total}
    state["personality"] = personality_key
    explanation = str(current_round.get("explanation", "")).strip()
    state["current_round"] = {}
    save_game_state(state)

    if is_correct:
        return (
            f"{profile['correct']}\n"
            f"Score: {correct}/{total}\n"
            f"{explanation}".strip()
        )

    return (
        f"{profile['incorrect']}\n"
        f"Expected: {expected}\n"
        f"Score: {correct}/{total}\n"
        f"{explanation}".strip()
    )


def set_personality(style: str) -> str:
    personality_key = _normalize_personality(style)
    profile = _resolve_personality_profile(personality_key)

    state = load_game_state()
    state["personality"] = personality_key
    state["personality_mode"] = "fixed"
    save_game_state(state)

    return (
        f"🎭 Quizmaster tone set to: {profile['label']} ({personality_key}).\n"
        f"{profile['status_note']}"
    )


def set_personality_mode(mode: str, weights: Any = None) -> str:
    mode_key = _resolve_personality_mode(mode)
    state = load_game_state()
    state["personality_mode"] = mode_key

    if weights is not None:
        state["personality_weights"] = _normalize_personality_weights(weights)

    save_game_state(state)

    if mode_key == "random_weighted":
        weight_map = _normalize_personality_weights(state.get("personality_weights", {}))
        breakdown = ", ".join(
            f"{key}={weight_map.get(key, 0.0):.2f}"
            for key in sorted(weight_map.keys())
        )
        return (
            "🎲 Personality mode set to random_weighted.\n"
            f"Weights: {breakdown}"
        )

    personality_key = _normalize_personality(str(state.get("personality", DEFAULT_PERSONALITY)))
    profile = _resolve_personality_profile(personality_key)
    return (
        "🧭 Personality mode set to fixed.\n"
        f"Current tone: {profile['label']} ({personality_key})"
    )


def set_personality_weights(weights: Dict[str, Any]) -> str:
    if not isinstance(weights, dict) or not weights:
        return "Error: Provide a non-empty 'weights' object keyed by personality name."

    state = load_game_state()
    merged: Dict[str, Any] = dict(state.get("personality_weights", {}))
    merged.update(weights)
    normalized = _normalize_personality_weights(merged)

    state["personality_weights"] = normalized
    state["personality_mode"] = "random_weighted"
    save_game_state(state)

    breakdown = ", ".join(
        f"{key}={normalized.get(key, 0.0):.2f}"
        for key in sorted(normalized.keys())
    )
    return (
        "🎚 Personality weights updated and random_weighted mode enabled.\n"
        f"Weights: {breakdown}"
    )


def list_personalities() -> str:
    state = load_game_state()
    mode = _resolve_personality_mode(str(state.get("personality_mode", "fixed")))
    weights = _normalize_personality_weights(state.get("personality_weights", {}))

    lines = ["Available quizmaster personalities:"]
    for key, profile in sorted(PERSONALITY_PROFILES.items(), key=lambda item: item[0]):
        lines.append(f"- {key}: {profile['label']} (w={weights.get(key, 0.0):.2f})")
    lines.append(f"Current mode: {mode}")
    lines.append("Use: /run_skill personality_engine {\"action\":\"set\",\"personality\":\"game_show_host\"}")
    lines.append("Use random mode: /run_skill personality_engine {\"action\":\"random\",\"weights\":{\"game_show_host\":0.7,\"supportive_coach\":0.2,\"grumpy_professor\":0.1}}")
    return "\n".join(lines)


def set_difficulty(level: str) -> str:
    normalized = _normalize_topic(level)
    state = load_game_state()
    state["difficulty"] = normalized
    save_game_state(state)
    return f"Difficulty set to '{normalized}'."


def reset_game() -> str:
    existing = load_game_state()
    personality_key = _normalize_personality(str(existing.get("personality", DEFAULT_PERSONALITY)))
    mode_key = _resolve_personality_mode(str(existing.get("personality_mode", "fixed")))
    weight_map = _normalize_personality_weights(existing.get("personality_weights", {}))

    state = _default_state()
    state["active"] = True
    state["mode"] = "game_loop"
    state["personality"] = personality_key
    state["personality_mode"] = mode_key
    state["personality_weights"] = weight_map
    save_game_state(state)
    return "Game state reset. Start with /run_skill gen_quiz or /run_skill gen_blank."


def end_game() -> str:
    state = load_game_state()
    score = state.get("score", {}) if isinstance(state.get("score", {}), dict) else {}
    correct = int(score.get("correct", 0) or 0)
    total = int(score.get("total", 0) or 0)

    state["active"] = False
    state["mode"] = ""
    state["current_round"] = {}
    save_game_state(state)

    return f"Game ended. Final score: {correct}/{total}."


def game_status() -> str:
    state = load_game_state()
    score = state.get("score", {}) if isinstance(state.get("score", {}), dict) else {}
    correct = int(score.get("correct", 0) or 0)
    total = int(score.get("total", 0) or 0)
    active = bool(state.get("active", False))
    mode = str(state.get("mode", "")).strip() or "(none)"
    topic = str(state.get("topic", "")).strip() or "(none)"
    personality_key = _normalize_personality(str(state.get("personality", DEFAULT_PERSONALITY)))
    profile = _resolve_personality_profile(personality_key)
    personality_mode = _resolve_personality_mode(str(state.get("personality_mode", "fixed")))
    personality_weights = _normalize_personality_weights(state.get("personality_weights", {}))
    weight_display = ", ".join(
        f"{key}:{personality_weights.get(key, 0.0):.2f}"
        for key in sorted(personality_weights.keys())
    )
    difficulty = str(state.get("difficulty", "normal")).strip() or "normal"
    has_round = bool(state.get("current_round", {}))

    return (
        "🎯 Game Status\n"
        f"active: {active}\n"
        f"mode: {mode}\n"
        f"topic: {topic}\n"
        f"personality: {profile['label']} ({personality_key})\n"
        f"personality_mode: {personality_mode}\n"
        f"personality_weights: {weight_display}\n"
        f"difficulty: {difficulty}\n"
        f"score: {correct}/{total}\n"
        f"awaiting_answer: {has_round}\n"
        f"note: {profile['status_note']}"
    )
