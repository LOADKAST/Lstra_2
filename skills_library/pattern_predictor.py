import json
from pathlib import Path
from typing import Any, Dict, List, Tuple


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def run(args: Dict[str, Any]) -> str:
    payload = args or {}
    top_n = _safe_int(payload.get("top_n", 5), default=5)
    top_n = max(1, min(top_n, 10))

    project_root = Path(__file__).resolve().parent.parent
    weights_path = project_root / "routing_weights.json"

    if not weights_path.exists():
        return "No routing weights matrix found. I need to observe your behavior longer."

    try:
        data = json.loads(weights_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
        return f"[ERROR] Could not analyze patterns: {exc}"

    entries = data.get("entries", {}) if isinstance(data, dict) else {}
    if not isinstance(entries, dict) or not entries:
        return "I don't have enough data to predict your patterns yet."

    patterns: List[Tuple[str, str, int, float]] = []
    for phrase, info in entries.items():
        if not isinstance(phrase, str) or not isinstance(info, dict):
            continue

        target_intent = str(info.get("target_intent", "unknown")).strip() or "unknown"
        evidence = _safe_int(info.get("evidence_count", 0), default=0)
        weight = _safe_float(info.get("weight", 0.0), default=0.0)

        if evidence <= 0 and weight <= 0.0:
            continue

        patterns.append((phrase, target_intent, evidence, weight))

    if not patterns:
        return "I don't have enough data to predict your patterns yet."

    patterns.sort(key=lambda item: (item[2], item[3], len(item[0].split())), reverse=True)

    lines = [
        "🧠 **Cognitive Pattern Analysis:**",
        "Based on your routing telemetry, here is what you use me for most:",
    ]

    for idx, (phrase, intent, evidence, weight) in enumerate(patterns[:top_n], start=1):
        lines.append(
            f"{idx}. You frequently ask about **'{phrase}'** "
            f"→ (Routes to: {intent.upper()} | Uses: {evidence} | Weight: {weight:.3f})"
        )

    return "\n".join(lines)
