import importlib.util
from pathlib import Path
from typing import Any, Dict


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


def run(args: Dict[str, Any]) -> str:
    payload = args or {}
    statement = str(payload.get("statement", payload.get("claim", ""))).strip()
    if not statement:
        return "Error: Provide a 'statement' to verify."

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

        system_prompt = (
            "You are a strict Logic Verifier and Fact Checker. Analyze the provided statement. "
            "Identify any logical fallacies, contradictions, or likely hallucinations. "
            "Output your analysis in three strict sections:\n"
            "1. CLAIM: (Summary of what is being claimed)\n"
            "2. LOGIC CHECK: (Any flaws in reasoning)\n"
            "3. VERDICT: (Valid, Flawed, or Needs External Verification)"
        )

        response = client.chat.completions.create(
            model=model_name,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": statement},
            ],
            temperature=0,
            max_tokens=350,
        )

        content = response.choices[0].message.content or ""
        return content.strip() or "Analysis failed."
    except (OpenAIError, ConnectionError, TimeoutError, TypeError, ValueError, RuntimeError, OSError) as exc:
        return f"[ERROR] Logic verification failed: {exc}"
