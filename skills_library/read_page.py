import urllib.error
from typing import Any, Dict


def run(args: Dict[str, Any]) -> str:
    url = str(args.get("url", "")).strip()
    if not url:
        return "[ERROR] A 'url' argument is required (e.g., {'url': 'https://example.com'})."

    try:
        import trafilatura
    except ImportError:
        return "[ERROR] The 'trafilatura' library is missing. Please run: pip install trafilatura"

    try:
        print(f"[WEB SCRAPER] Fetching and parsing: {url}")

        downloaded = trafilatura.fetch_url(url)
        if downloaded is None:
            return (
                f"[ERROR] Could not connect to {url}. "
                "The site might be down or blocking automated bots."
            )

        text = trafilatura.extract(
            downloaded,
            include_comments=False,
            include_tables=True,
            no_fallback=False,
            output_format="markdown",
        )

        if not text:
            return (
                f"[ERROR] Connected to {url}, "
                "but could not find any readable article text."
            )

        raw_max_chars = args.get("max_chars", 8000)
        try:
            max_chars = int(raw_max_chars)
        except (TypeError, ValueError):
            max_chars = 8000
        max_chars = max(500, min(max_chars, 50000))

        if len(text) > max_chars:
            text = text[:max_chars] + "\n\n...[TEXT TRUNCATED FOR LENGTH]"

        return f"--- EXTRACTED TEXT FROM {url} ---\n\n{text}"

    except (
        urllib.error.URLError,
        urllib.error.HTTPError,
        OSError,
        RuntimeError,
        ValueError,
        TypeError,
    ) as exc:
        return f"[ERROR] Page extraction failed: {exc}"
