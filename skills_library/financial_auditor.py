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

def run(args: Dict[str, Any]) -> str:
    payload = args or {}
    ticker = str(payload.get("ticker", "")).strip().upper()
    
    if not ticker:
        return "Error: 'ticker' argument is required (e.g., {'ticker': 'NVDA'})."

    try:
        from openai import OpenAI, OpenAIError
    except ImportError:
        return "[ERROR] Missing dependency: openai. Install with 'pip install openai'."

    # 1. Dynamically Load Decoupled Engines
    try:
        finance_module = _load_project_module("src/engines/finance_engine.py", "finance_engine_runtime")
        news_module = _load_project_module("src/engines/news_engine.py", "news_engine_runtime")
        llm_endpoint_module = _load_project_module("src/infrastructure/llm_client.py", "llm_client_runtime")
    except (OSError, ImportError, FileNotFoundError) as exc:
        return f"[ERROR] Could not load dependencies: {exc}"

    # 2. Fetch Live Market Data & Sentiment
    try:
        stock_data = str(finance_module.get_live_stock_quote(ticker))
        news_data = str(news_module.fetch_top_news(ticker, max_results=5))
    except Exception as exc:
        return f"[ERROR] Failed to fetch market data from APIs: {exc}"

    # 3. Setup the Reasoning Model Pipeline
    get_local_llm_base_url = getattr(llm_endpoint_module, "get_local_llm_base_url", None)
    if not callable(get_local_llm_base_url):
        return "[ERROR] llm_client.get_local_llm_base_url is not callable."
        
    base_url = str(get_local_llm_base_url())
    client = OpenAI(base_url=base_url, api_key="sk-local-token")
    model_name = str(payload.get("model", "local-model")).strip() or "local-model"

    system_prompt = (
        "You are an elite hedge-fund quantitative analyst and financial forecaster. "
        "Synthesize the provided live stock data and recent news headlines into a "
        "comprehensive, high-conviction financial sentiment report. "
        "Output your analysis in strict Markdown with the following sections:\n"
        "1. EXECUTIVE SUMMARY\n"
        "2. PRICE ACTION & MARKET CONTEXT\n"
        "3. SENTIMENT ANALYSIS (based on news)\n"
        "4. SHORT-TERM MOMENTUM PREDICTION\n\n"
        "Do not hallucinate numbers. Rely solely on the provided data."
    )

    user_prompt = f"Target Asset: {ticker}\n\nLive Market Data:\n{stock_data}\n\nRecent News:\n{news_data}"

    # 4. Stream Synthesis (Guarded against context drops)
    try:
        response = client.chat.completions.create(
            model=model_name,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.2, # Keep hallucination risk extremely low for financial data
            max_tokens=4000, 
            stream=True, 
        )
        
        content_chunks = []
        for chunk in response:
            if not chunk.choices:
                continue
            
            delta_dict = chunk.choices[0].delta.model_dump()
            chunk_text = delta_dict.get("content") or ""
            if chunk_text:
                content_chunks.append(chunk_text)
                
        content = "".join(content_chunks)
        
        if not content.strip():
            return "[ERROR] Financial synthesis returned no content. The payload may have exceeded the context window."

        return f"### Financial Sentiment Audit: {ticker}\n\n{content.strip()}"
        
    except (OpenAIError, ConnectionError, TimeoutError, TypeError, ValueError, RuntimeError, OSError) as exc:
        return f"[ERROR] Financial synthesis failed: {exc}"
