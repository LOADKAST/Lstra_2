import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict


def _load_env() -> None:
    """Load KEY=VALUE pairs from .env without overriding existing environment variables."""
    env_path = Path(__file__).resolve().parent.parent.parent / ".env"
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not key or key in os.environ:
            continue
        os.environ[key] = value.strip().strip('"').strip("'")


_load_env()


def _as_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def get_live_stock_quote(ticker: str) -> str:
    """Fetches real-time stock quote from Finnhub /quote endpoint."""
    api_key = os.getenv("FINNHUB_API_KEY", "").strip()
    if not api_key or api_key == "your_actual_finnhub_key":
        return "[ERROR] Finnhub API key is missing. Please add it to your .env file."

    symbol = ticker.strip().upper()
    if not symbol:
        return "[ERROR] No ticker symbol provided."

    encoded_symbol = urllib.parse.quote(symbol)
    url = f"https://finnhub.io/api/v1/quote?symbol={encoded_symbol}&token={api_key}"

    try:
        request = urllib.request.Request(url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(request, timeout=10) as response:
            payload = response.read().decode("utf-8", errors="replace")
        data: Dict[str, Any] = json.loads(payload)
    except (
        urllib.error.URLError,
        urllib.error.HTTPError,
        TimeoutError,
        OSError,
        ValueError,
        json.JSONDecodeError,
    ) as exc:
        print(f"[FINANCE ENGINE WARN] Finnhub failed: {exc}")
        return f"[ERROR] Could not retrieve data for {symbol}. Verify the symbol and your API key."

    if not isinstance(data, dict):
        return f"[ERROR] Invalid response format for {symbol}."

    current_price = _as_float(data.get("c"), default=0.0)
    if current_price <= 0:
        return (
            f"Could not find live trading data for ticker symbol: '{symbol}'. "
            "Please ensure it is a valid ticker."
        )

    price_change = _as_float(data.get("d"), default=0.0)
    percent_change = _as_float(data.get("dp"), default=0.0)
    daily_high = _as_float(data.get("h"), default=0.0)
    daily_low = _as_float(data.get("l"), default=0.0)
    open_price = _as_float(data.get("o"), default=0.0)
    prev_close = _as_float(data.get("pc"), default=0.0)

    lines = [
        f"--- LIVE MARKET DATA: {symbol} ---",
        f"Current Price:  ${current_price:.2f}",
        f"Change Today:   ${price_change:.2f} ({percent_change:.2f}%)",
        f"Today's High:   ${daily_high:.2f}",
        f"Today's Low:    ${daily_low:.2f}",
        f"Open Price:     ${open_price:.2f}",
        f"Prev. Close:    ${prev_close:.2f}",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    print(get_live_stock_quote("AAPL"))
