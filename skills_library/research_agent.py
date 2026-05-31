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


def _call_noarg(value: Any, label: str) -> Any:
    if not callable(value):
        raise TypeError(f"{label} is not callable.")
    return value()


def run(args: Dict[str, Any]) -> str:
    payload = args or {}
    topic = str(payload.get("topic", "")).strip()
    if not topic:
        return "Error: Please provide a 'topic' for deep research."

    try:
        from openai import OpenAI, OpenAIError
    except ImportError:
        return "[ERROR] Missing dependency: openai. Install with 'pip install openai'."

    try:
        web_engine_module = _load_project_module("src/engines/web_engine.py", "web_engine_runtime")
        llm_endpoint_module = _load_project_module("src/infrastructure/llm_client.py", "llm_client_runtime")
    except (OSError, ImportError, FileNotFoundError) as exc:
        return f"[ERROR] Could not load dependencies: {exc}"

    web_engine_cls = getattr(web_engine_module, "WebEngine", None)
    no_results_marker = str(getattr(web_engine_module, "NO_GROUNDED_WEB_RESULTS", "[NO_GROUNDED_RESULTS]"))
    get_local_llm_base_url = getattr(llm_endpoint_module, "get_local_llm_base_url", None)

    max_results = _coerce_int(payload.get("max_results", 3), default=3, minimum=1, maximum=5)
    # Bumped to 4000/8192 to give reasoning models enough room to think
    max_tokens = _coerce_int(payload.get("max_tokens", 4000), default=4000, minimum=200, maximum=8192)
    temperature = _coerce_float(payload.get("temperature", 0.2), default=0.2, minimum=0.0, maximum=1.0)

    try:
        engine = _call_noarg(web_engine_cls, "web_engine.WebEngine")
        if hasattr(engine, "extract_page_text"):
            engine.extract_page_text = True
        if hasattr(engine, "extract_results_limit"):
            engine.extract_results_limit = max_results

        perform_web_search = getattr(engine, "perform_web_search", None)
        if not callable(perform_web_search):
            return "[ERROR] WebEngine.perform_web_search is not callable."

        raw_web_data = str(perform_web_search(topic, max_results=max_results))
        if not raw_web_data.strip():
            return f"Research failed. No data was returned for: {topic}"

        if no_results_marker in raw_web_data or "[NO_GROUNDED_RESULTS]" in raw_web_data:
            return f"Research failed. Could not find reliable data on: {topic}"

        base_url = str(_call_noarg(get_local_llm_base_url, "llm_client.get_local_llm_base_url"))
        client = OpenAI(base_url=base_url, api_key="sk-local-token")
        model_name = str(payload.get("model", "local-model")).strip() or "local-model"

        system_prompt = (
            "You are an expert Research Analyst. Synthesize the provided raw web extracts "
            "into a comprehensive, well-structured, and highly informative report. "
            "Use bullet points, bold text for key terms, and maintain a professional tone."
        )

        # Force streaming to prevent silent endpoint drops during heavy synthesis
        response = client.chat.completions.create(
            model=model_name,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Research topic: {topic}\n\nRaw Data:\n{raw_web_data}"},
            ],
            temperature=temperature,
            max_tokens=max_tokens,
            stream=True, 
        )
        
        # Manually collect the streaming chunks
        content_chunks = []
        for chunk in response:
            # Safety catch: skip chunks that contain no choices (like final usage stats)
            if not chunk.choices:
                continue
            
            delta_dict = chunk.choices[0].delta.model_dump()
            chunk_text = delta_dict.get("content") or ""
            if chunk_text:
                content_chunks.append(chunk_text)
                
        content = "".join(content_chunks)
        
        if not content.strip():
            return "[ERROR] Research synthesis returned no content. The raw web data likely exceeded the local model's maximum context window."

        return f"### Deep Research Report: {topic.title()}\n\n{content.strip()}"
    except (OpenAIError, ConnectionError, TimeoutError, TypeError, ValueError, RuntimeError, OSError) as exc:
        return f"[ERROR] Research execution failed: {exc}"
