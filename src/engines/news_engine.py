import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List

NEWS_TIMEOUT_SECONDS = 10
DEFAULT_USER_AGENT = "AstraBot/3.0"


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


def _request_json(url: str) -> Dict[str, Any]:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": DEFAULT_USER_AGENT,
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=NEWS_TIMEOUT_SECONDS) as response:
        payload = response.read().decode("utf-8", errors="replace")
    data = json.loads(payload)
    if not isinstance(data, dict):
        return {}
    return data


def _format_articles(topic: str, articles: List[Dict[str, Any]], provider_label: str) -> str:
    if not articles:
        return ""

    lines = [f"--- TOP NEWS FOR: {topic.upper()} ({provider_label}) ---"]
    for idx, article in enumerate(articles, start=1):
        title = str(article.get("title", "No Title")).strip() or "No Title"
        description = str(article.get("description", "No Description")).strip() or "No Description"

        raw_source = article.get("source", {})
        source_name = "Unknown Source"
        if isinstance(raw_source, dict):
            source_name = str(raw_source.get("name", source_name)).strip() or source_name

        article_url = str(article.get("url", "")).strip()

        lines.append(f"{idx}. {title} ({source_name})")
        lines.append(f"   Summary: {description}")
        if article_url:
            lines.append(f"   Source: {article_url}")
        lines.append("")

    return "\n".join(lines).strip()


def get_news_from_gnews(topic: str, max_results: int = 3) -> str:
    """Primary provider: GNews.io."""
    api_key = os.getenv("GNEWS_API_KEY", "").strip()
    if not api_key or api_key == "your_gnews_key_here":
        return ""

    q = topic.strip() or "world"
    limit = max(1, min(int(max_results), 10))
    params = urllib.parse.urlencode(
        {
            "q": q,
            "lang": "en",
            "max": limit,
            "apikey": api_key,
        }
    )
    url = f"https://gnews.io/api/v4/search?{params}"

    try:
        data = _request_json(url)
    except (
        urllib.error.URLError,
        urllib.error.HTTPError,
        TimeoutError,
        ValueError,
        json.JSONDecodeError,
        OSError,
    ) as exc:
        print(f"[NEWS ENGINE WARN] GNews failed: {exc}")
        return ""

    articles = data.get("articles", [])
    if not isinstance(articles, list):
        return ""

    normalized_articles = [item for item in articles if isinstance(item, dict)]
    return _format_articles(q, normalized_articles[:limit], "GNews")


def get_news_from_newsapi(topic: str, max_results: int = 3) -> str:
    """Fallback provider: NewsAPI.org."""
    api_key = os.getenv("NEWSAPI_KEY", "").strip()
    if not api_key or api_key == "your_newsapi_key_here":
        return ""

    q = topic.strip() or "world"
    limit = max(1, min(int(max_results), 20))
    params = urllib.parse.urlencode(
        {
            "q": q,
            "language": "en",
            "pageSize": limit,
            "sortBy": "relevancy",
            "apiKey": api_key,
        }
    )
    url = f"https://newsapi.org/v2/everything?{params}"

    try:
        data = _request_json(url)
    except (
        urllib.error.URLError,
        urllib.error.HTTPError,
        TimeoutError,
        ValueError,
        json.JSONDecodeError,
        OSError,
    ) as exc:
        print(f"[NEWS ENGINE WARN] NewsAPI failed: {exc}")
        return ""

    articles = data.get("articles", [])
    if not isinstance(articles, list):
        return ""

    normalized_articles = [item for item in articles if isinstance(item, dict)]
    return _format_articles(q, normalized_articles[:limit], "NewsAPI")


def fetch_top_news(topic: str, max_results: int = 3) -> str:
    """Try GNews first, then fallback to NewsAPI."""
    query = topic.strip() or "world"
    print(f"[NEWS ENGINE] Fetching live news for: '{query}'...")

    gnews_data = get_news_from_gnews(query, max_results=max_results)
    if gnews_data:
        return gnews_data

    newsapi_data = get_news_from_newsapi(query, max_results=max_results)
    if newsapi_data:
        return newsapi_data

    return (
        f"[ERROR] Could not retrieve news for '{query}'. "
        "All API endpoints failed, returned empty results, or API keys are missing."
    )


if __name__ == "__main__":
    print(fetch_top_news("Artificial Intelligence"))
