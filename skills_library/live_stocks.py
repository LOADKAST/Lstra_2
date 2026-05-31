import importlib.util
from pathlib import Path
from typing import Any, Dict, Protocol, runtime_checkable


@runtime_checkable
class _FinanceModuleContract(Protocol):
    def get_live_stock_quote(self, ticker: str) -> str:
        ...


def _load_finance_module():
    project_root = Path(__file__).resolve().parent.parent
    module_path = project_root / "src" / "engines" / "finance_engine.py"
    if not module_path.exists():
        raise FileNotFoundError(f"finance_engine.py not found at: {module_path}")

    spec = importlib.util.spec_from_file_location("finance_engine_runtime", module_path)
    if spec is None or spec.loader is None:
        raise ImportError("Unable to load finance_engine module spec.")

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(args: Dict[str, Any]) -> str:
    payload = args or {}
    ticker_input = str(payload.get("ticker", "")).strip().upper()
    if not ticker_input:
        return "Error: 'ticker' argument is required (e.g., 'AAPL')."

    try:
        module = _load_finance_module()
    except (OSError, ImportError, FileNotFoundError) as exc:
        return f"[ERROR] Could not load finance_engine: {exc}"

    if not isinstance(module, _FinanceModuleContract):
        return "[ERROR] finance_engine.get_live_stock_quote is not callable."

    # Parse potential comma/space separated tickers
    tickers = [t.strip() for t in ticker_input.replace(",", " ").split() if t.strip()]
    if not tickers:
        return "Error: No valid tickers provided."

    results = []
    for symbol in tickers:
        try:
            res = str(module.get_live_stock_quote(symbol))
            results.append(res)
        except (TypeError, ValueError, RuntimeError, OSError) as exc:
            results.append(f"[ERROR] Could not retrieve data for {symbol}: {exc}")

    return "\n\n".join(results)
