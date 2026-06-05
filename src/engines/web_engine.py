import importlib
import gzip
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import warnings
import zlib
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import List, Optional

SEARCH_PROVIDER_TIMEOUT_SECONDS = 12
DEFAULT_PAGE_EXTRACT_TIMEOUT_SECONDS = 8
DEFAULT_PAGE_EXTRACT_RESULTS = 2
DEFAULT_PAGE_EXTRACT_MAX_CHARS = 900
PAGE_FETCH_MAX_BYTES = 500_000
NO_GROUNDED_WEB_RESULTS = (
    "[NO_GROUNDED_RESULTS] I couldn't find reliable current web results for this query. "
    "Please verify with a live source."
)
TEMPORAL_QUERY_MARKERS = (
    "news",
    "today",
    "latest",
    "current",
    "update",
    "breaking",
    "2026",
)

WEB_QUERY_PREFIX_PATTERN = re.compile(
    r"^\s*(?:please\s+)?(?:do\s+a\s+)?(?:could\s+you\s+)?"
    r"(?:web\s+)?(?:search|find|look\s+up|read|tell\s+me\s+about|summarize|what\s+is|who\s+is|where\s+is|when\s+is|why\s+is|how\s+to|give\s+me\s+your\s+opinion\s+on|what\s+do\s+you\s+think\s+of|can\s+you\s+find|give\s+me\s+info\s+on)"
    r"(?:\s+(?:on|for|about))?\s+",
    flags=re.IGNORECASE,
)
COMMON_QUERY_TYPO_FIXES = {
    "natinal": "national",
    "califonina": "california",
    "californa": "california",
}


def _load_local_env_file(env_path: Optional[Path] = None) -> None:
    """Load simple KEY=VALUE pairs from .env (without overriding existing env vars)."""
    path = env_path or Path(__file__).resolve().with_name(".env")
    if not path.exists():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not key or key in os.environ:
            continue
        os.environ[key] = value.strip().strip('"').strip("'")


def _coerce_bool_env(var_name: str, default: bool) -> bool:
    raw = os.getenv(var_name)
    if raw is None:
        return default

    value = raw.strip().lower()
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off"}:
        return False
    return default


def _coerce_int_env(var_name: str, default: int, minimum: int, maximum: int) -> int:
    raw = os.getenv(var_name, "").strip()
    if not raw:
        return default

    try:
        parsed = int(raw)
    except (TypeError, ValueError):
        return default

    return max(minimum, min(maximum, parsed))


_load_local_env_file()

try:
    DDGS = importlib.import_module("ddgs").DDGS
    DDGSException = importlib.import_module("ddgs.exceptions").DDGSException
except (ImportError, AttributeError):
    DDGS = importlib.import_module("duckduckgo_search").DDGS

    class DDGSException(Exception):
        """Fallback exception shim when ddgs.exceptions is unavailable."""

    warnings.filterwarnings(
        "ignore",
        message=r"This package \(`duckduckgo_search`\) has been renamed to `ddgs`!.*",
        category=RuntimeWarning,
    )


@dataclass
class SearchResult:
    title: str
    snippet: str
    url: str
    source: str
    confidence: float


class _ReadableHTMLExtractor(HTMLParser):
    """Very lightweight HTML-to-text extractor tuned for search result enrichment."""

    _SKIP_TAGS = {
        "script",
        "style",
        "noscript",
        "svg",
        "canvas",
        "iframe",
        "form",
        "nav",
        "footer",
        "header",
    }
    _BLOCK_TAGS = {
        "p",
        "br",
        "div",
        "section",
        "article",
        "li",
        "ul",
        "ol",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "blockquote",
        "pre",
        "tr",
        "table",
    }

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._chunks: List[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:  # type: ignore[override]
        normalized_tag = tag.lower()
        if normalized_tag in self._SKIP_TAGS:
            self._skip_depth += 1
            return

        if self._skip_depth > 0:
            return

        if normalized_tag in self._BLOCK_TAGS:
            self._chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:  # type: ignore[override]
        normalized_tag = tag.lower()
        if normalized_tag in self._SKIP_TAGS:
            self._skip_depth = max(0, self._skip_depth - 1)
            return

        if self._skip_depth > 0:
            return

        if normalized_tag in self._BLOCK_TAGS:
            self._chunks.append("\n")

    def handle_data(self, data: str) -> None:  # type: ignore[override]
        if self._skip_depth > 0:
            return
        text = data.strip()
        if text:
            self._chunks.append(text)

    def get_text(self, max_chars: int) -> str:
        raw = " ".join(self._chunks)
        raw = re.sub(r"\s*\n\s*", "\n", raw)
        raw = re.sub(r"[ \t]+", " ", raw)
        lines = [line.strip() for line in raw.splitlines() if line.strip()]
        normalized = " ".join(lines)
        if len(normalized) > max_chars:
            return normalized[:max_chars].rstrip() + "..."
        return normalized


class WebEngine:
    """Provider-chain web engine with safety gate.

    Provider priority:

    1) Brave Search API (if BRAVE_API_KEY is available)
    2) DDGS
    3) Wikipedia fallback (disabled for fresh/temporal queries)
    """

    def __init__(self, timeout_seconds: int = SEARCH_PROVIDER_TIMEOUT_SECONDS) -> None:
        self.timeout_seconds = timeout_seconds
        self.extract_page_text = _coerce_bool_env("WEB_ENGINE_EXTRACT_PAGE_TEXT", True)
        self.extract_results_limit = _coerce_int_env(
            "WEB_ENGINE_EXTRACT_RESULTS",
            DEFAULT_PAGE_EXTRACT_RESULTS,
            minimum=0,
            maximum=10,
        )
        self.extract_max_chars = _coerce_int_env(
            "WEB_ENGINE_EXTRACT_MAX_CHARS",
            DEFAULT_PAGE_EXTRACT_MAX_CHARS,
            minimum=200,
            maximum=4000,
        )
        self.extract_timeout_seconds = _coerce_int_env(
            "WEB_ENGINE_EXTRACT_TIMEOUT_SECONDS",
            DEFAULT_PAGE_EXTRACT_TIMEOUT_SECONDS,
            minimum=2,
            maximum=30,
        )

    def _extract_text_from_url(self, url: str) -> str:
        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/126.0.0.0 Safari/537.36"
                ),
                "Accept-Encoding": "gzip, deflate",
            },
        )

        try:
            with urllib.request.urlopen(request, timeout=self.extract_timeout_seconds) as response:
                content_type = str(response.headers.get("Content-Type", "")).lower()
                content_encoding = str(response.headers.get("Content-Encoding", "")).lower()
                raw = response.read(PAGE_FETCH_MAX_BYTES)

                if content_encoding == "gzip":
                    try:
                        raw = gzip.decompress(raw)
                    except (EOFError, zlib.error, OSError) as e:
                        print(f"[WEB ENGINE] Warning: Gzip decompression failed for {url}. Skipping source.")
                        return ""
                elif content_encoding == "deflate":
                    try:
                        raw = zlib.decompress(raw)
                    except zlib.error:
                        raw = zlib.decompress(raw, -zlib.MAX_WBITS)
        except (
            urllib.error.URLError,
            urllib.error.HTTPError,
            TimeoutError,
            OSError,
            ValueError,
            zlib.error,
            gzip.BadGzipFile,
            EOFError,
        ):
            return ""

        charset_match = re.search(r"charset=([\w\-]+)", content_type)
        charset = charset_match.group(1) if charset_match else "utf-8"
        text_payload = raw.decode(charset, errors="replace")

        if "text/html" in content_type or "<html" in text_payload.lower():
            parser = _ReadableHTMLExtractor()
            parser.feed(text_payload)
            parser.close()
            return parser.get_text(self.extract_max_chars)

        if content_type.startswith("text/") or "json" in content_type:
            compact = re.sub(r"\s+", " ", text_payload).strip()
            if len(compact) > self.extract_max_chars:
                return compact[: self.extract_max_chars].rstrip() + "..."
            return compact

        return ""

    def _normalize_search_query(self, query: str) -> str:
        cleaned = query.strip()
        if not cleaned:
            return ""

        # 1. Strip conversational prefixes and fillers
        cleaned = WEB_QUERY_PREFIX_PATTERN.sub("", cleaned)
        filler_phrases = ["give me a ", "search the web for ", "do a websearch on ", "today stocks", "look up "]
        lowered = cleaned.lower()
        for phrase in filler_phrases:
            lowered = lowered.replace(phrase, "")

        # 2. Collapse extra spaces
        lowered = re.sub(r"\s+", " ", lowered).strip()

        # 3. Apply Typo Fixes
        for typo, fixed in COMMON_QUERY_TYPO_FIXES.items():
            lowered = re.sub(rf"\b{re.escape(typo)}\b", fixed, lowered)

        # 4. Scope Injection (US News)
        has_us_scope = any(
            token in lowered
            for token in ("united states", "u.s.", "us ", " usa", "america")
        )
        if "national news" in lowered and not has_us_scope:
            lowered = f"{lowered} united states"
        if (
            "local news" in lowered
            and " for " not in lowered
            and " in " not in lowered
            and not has_us_scope
        ):
            lowered = f"{lowered} united states"

        return lowered.strip() or query.strip()

    def _query_prefers_fresh_sources(self, query: str) -> bool:
        lowered = query.lower()
        return any(marker in lowered for marker in TEMPORAL_QUERY_MARKERS)

    def _search_brave(self, query: str, max_results: int) -> List[SearchResult]:
        api_key = os.getenv("BRAVE_API_KEY", "").strip()
        if not api_key:
            return []

        params = urllib.parse.urlencode(
            {
                "q": query,
                "count": max(1, min(max_results, 20)),
                "search_lang": "en",
                "safesearch": "moderate",
            }
        )
        request = urllib.request.Request(
            f"https://api.search.brave.com/res/v1/web/search?{params}",
            headers={
                "Accept": "application/json",
                "X-Subscription-Token": api_key,
            },
        )

        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                payload = json.loads(response.read().decode("utf-8", errors="replace"))
        except (
            urllib.error.URLError,
            urllib.error.HTTPError,
            json.JSONDecodeError,
            TimeoutError,
            ValueError,
        ):
            return []

        results: List[SearchResult] = []
        web_hits = payload.get("web", {}).get("results", [])
        if not isinstance(web_hits, list):
            return []

        for item in web_hits[:max_results]:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title", "")).strip()
            url = str(item.get("url", "")).strip()
            snippet = str(item.get("description", "")).strip()
            if title and url:
                results.append(
                    SearchResult(
                        title=title,
                        snippet=snippet,
                        url=url,
                        source="brave",
                        confidence=0.90,
                    )
                )
        return results

    def _search_ddgs(self, query: str, max_results: int) -> List[SearchResult]:
        try:
            with DDGS() as ddgs:
                raw_results = list(ddgs.text(query, max_results=max_results))
        except (DDGSException, ValueError, OSError, TypeError, RuntimeError):
            return []

        results: List[SearchResult] = []
        for item in raw_results:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title", "")).strip()
            snippet = str(item.get("body", "")).strip()
            href = str(item.get("href", "")).strip()
            if title and href:
                results.append(
                    SearchResult(
                        title=title,
                        snippet=snippet,
                        url=href,
                        source="ddgs",
                        confidence=0.85,
                    )
                )
        return results

    def _search_wikipedia(self, query: str, max_results: int) -> List[SearchResult]:
        params = urllib.parse.urlencode(
            {
                "action": "query",
                "list": "search",
                "srsearch": query,
                "srlimit": str(max(1, min(max_results, 20))),
                "format": "json",
                "utf8": "1",
            }
        )
        url = f"https://en.wikipedia.org/w/api.php?{params}"

        try:
            with urllib.request.urlopen(url, timeout=self.timeout_seconds) as response:
                payload = json.loads(response.read().decode("utf-8", errors="replace"))
        except (
            urllib.error.URLError,
            urllib.error.HTTPError,
            json.JSONDecodeError,
            TimeoutError,
            ValueError,
        ):
            return []

        results: List[SearchResult] = []
        for item in payload.get("query", {}).get("search", []):
            if not isinstance(item, dict):
                continue
            title = str(item.get("title", "")).strip()
            snippet_html = str(item.get("snippet", "")).strip()
            snippet = re.sub(r"<[^>]+>", "", snippet_html)
            if not title:
                continue
            wiki_url = "https://en.wikipedia.org/wiki/" + urllib.parse.quote(
                title.replace(" ", "_")
            )
            results.append(
                SearchResult(
                    title=title,
                    snippet=snippet,
                    url=wiki_url,
                    source="wikipedia",
                    confidence=0.75,
                )
            )
        return results

    def _search_provider_chain(self, query: str, max_results: int = 3) -> List[SearchResult]:
        providers = [self._search_brave, self._search_ddgs]
        if not self._query_prefers_fresh_sources(query):
            providers.append(self._search_wikipedia)

        for provider in providers:
            results = provider(query, max_results=max_results)
            if len(results) >= 1:
                return results

        return []

    def perform_web_search(self, query: str, max_results: int = 3) -> str:
        """Run provider chain with no-results safety gate."""
        normalized_query = self._normalize_search_query(query)
        results = self._search_provider_chain(normalized_query, max_results=max_results)
        if not results:
            return NO_GROUNDED_WEB_RESULTS

        lines: List[str] = []
        for idx, item in enumerate(results[:max_results], start=1):
            lines.append(
                f"{idx}. {item.title} [{item.source.upper()} | conf={item.confidence:.2f}]"
            )
            if item.snippet:
                lines.append(f"   {item.snippet}")
            if item.url:
                lines.append(f"   Source: {item.url}")

            if (
                self.extract_page_text
                and idx <= self.extract_results_limit
                and item.url
            ):
                extracted_text = self._extract_text_from_url(item.url)
                if extracted_text:
                    lines.append(f"   Page extract: {extracted_text}")

        return "\n".join(lines)


__all__ = ["WebEngine", "SearchResult", "NO_GROUNDED_WEB_RESULTS"]
