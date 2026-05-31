import importlib.util
from pathlib import Path
from typing import Any, Dict, List, Tuple


def _load_project_module(filename: str, module_name: str):
    project_root = Path(__file__).resolve().parent.parent
    module_path = project_root / filename
    if not module_path.exists():
        raise FileNotFoundError(f"{filename} not found at: {module_path}")

    spec = importlib.util.spec_from_file_location(module_name, module_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to load module spec for {filename}.")

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _call_noarg(value: Any, label: str) -> Any:
    if not callable(value):
        raise TypeError(f"{label} is not callable.")
    return value()


def _coerce_int(value: Any, default: int, minimum: int, maximum: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = default
    return max(minimum, min(maximum, parsed))


def _coerce_float(value: Any, default: float, minimum: float, maximum: float) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        parsed = default
    return max(minimum, min(maximum, parsed))


def _normalize_personas(raw: Any) -> List[str]:
    if isinstance(raw, list):
        candidates = raw
    elif isinstance(raw, str):
        candidates = [segment.strip() for segment in raw.split(",")]
    else:
        candidates = []

    personas: List[str] = []
    seen = set()
    for candidate in candidates:
        text = str(candidate).strip()
        if not text:
            continue
        key = text.lower()
        if key in seen:
            continue
        seen.add(key)
        personas.append(text)

    return personas[:5]


def _build_system_prompt(topic: str, persona_count: int, personas: List[str]) -> Tuple[str, int]:
    if personas:
        selected = personas[:5]
        if len(selected) < 2:
            return "", 0

        personas_block = "\n".join(
            f"{idx}. **{role}**: [2-3 sentences arguing their specific viewpoint]"
            for idx, role in enumerate(selected, start=1)
        )
        system_prompt = (
            "You are a master mediator and cognitive synthesizer. Analyze the user's topic by adopting the exact personas listed below. "
            f"Each perspective should be concrete, distinct, and relevant to the topic: '{topic}'.\n\n"
            "Output your response strictly in the following format:\n"
            "### Perspectives\n"
            f"{personas_block}\n\n"
            "### Synthesized Verdict\n"
            "[A balanced, cohesive paragraph that weighs trade-offs and delivers a well-rounded recommendation.]"
        )
        return system_prompt, len(selected)

    system_prompt = (
        "You are a master mediator and cognitive synthesizer. The user will provide a topic or prompt. "
        f"Analyze it using exactly {persona_count} distinct, highly relevant personas "
        f"for this topic: '{topic}'. "
        "(for example: pragmatic domain expert, skeptical critic, optimistic innovator, cautious user, ethicist, regulator).\n\n"
        "Output your response strictly in the following format:\n"
        "### Perspectives\n"
        "1. **[Persona Name/Role]**: [2-3 sentences arguing their specific viewpoint]\n"
        "2. **[Persona Name/Role]**: [2-3 sentences arguing their specific viewpoint]\n"
        "... (continue for the requested number of personas)\n\n"
        "### Synthesized Verdict\n"
        "[A balanced, cohesive paragraph that weighs trade-offs and delivers a well-rounded recommendation.]"
    )
    return system_prompt, persona_count


def run(args: Dict[str, Any]) -> str:
    payload = args or {}
    topic = str(payload.get("topic", payload.get("prompt", ""))).strip()
    if not topic:
        return "Error: Please provide a 'topic' or 'prompt' to analyze."

    personas = _normalize_personas(payload.get("personas"))
    persona_count = _coerce_int(payload.get("count", 3), default=3, minimum=2, maximum=5)

    system_prompt, effective_count = _build_system_prompt(topic, persona_count, personas)
    if not system_prompt or effective_count < 2:
        return "Error: Provide at least two valid personas when using the 'personas' argument."

    temperature = _coerce_float(payload.get("temperature", 0.7), default=0.7, minimum=0.0, maximum=1.0)
    max_tokens = _coerce_int(payload.get("max_tokens", 1000), default=1000, minimum=300, maximum=1800)

    try:
        from openai import OpenAI, OpenAIError
    except ImportError:
        return "[ERROR] Missing dependency: openai. Install with 'pip install openai'."

    try:
        llm_endpoint_module = _load_project_module("src/infrastructure/llm_client.py", "llm_client_runtime")
        get_local_llm_base_url = getattr(llm_endpoint_module, "get_local_llm_base_url", None)
        base_url = str(_call_noarg(get_local_llm_base_url, "llm_client.get_local_llm_base_url"))

        client = OpenAI(base_url=base_url, api_key="sk-local-token")
        model_name = str(payload.get("model", "local-model")).strip() or "local-model"

        response = client.chat.completions.create(
            model=model_name,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Analyze this topic/prompt: {topic}"},
            ],
            temperature=temperature,
            max_tokens=max_tokens,
        )

        content = response.choices[0].message.content or ""
        return content.strip() or "Analysis failed."
    except (OpenAIError, ConnectionError, TimeoutError, TypeError, ValueError, RuntimeError, OSError) as exc:
        return f"[ERROR] Perspective Analysis Failed: {exc}"
