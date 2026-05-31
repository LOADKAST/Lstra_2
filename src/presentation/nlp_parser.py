import re
import json
from typing import Optional, Tuple, Dict, Any, cast

from domain.memory import MemoryManager
from routing_weights import CORRECTION_COMMAND_TO_INTENT

def _rewrite_news_request_as_skill_command(user_input: str) -> tuple[str, Optional[str]]:
    """Intercept natural-language news requests and rewrite to /run_skill live_news."""
    if not user_input.strip() or user_input.strip().lower().startswith("/run_skill "):
        return user_input, None

    trigger_pattern = re.compile(
        r"\b(news about|news on|latest news(?: on)?|current news for|news regarding)\b",
        flags=re.IGNORECASE,
    )
    if not trigger_pattern.search(user_input):
        return user_input, None

    topic_pattern = re.compile(
        r"\b(?:news about|news on|latest news(?: on)?|current news for|news regarding)\s+(.*)",
        flags=re.IGNORECASE,
    )
    topic_match = topic_pattern.search(user_input)
    topic = topic_match.group(1).strip().strip("?.!,\"'") if topic_match else "world"
    topic = re.sub(r"\s+", " ", topic).strip()
    follow_up_split = re.split(
        r"\s+(?:and|then)\s+(?:translate|summarize|explain|tell|write|list|compare|analyze)\b",
        topic,
        maxsplit=1,
        flags=re.IGNORECASE,
    )
    if follow_up_split:
        topic = follow_up_split[0].strip(" ?!.,;:\"'")
    if not topic:
        topic = "world"

    rewritten = f"/run_skill live_news {json.dumps({'topic': topic}, ensure_ascii=False)}"
    return rewritten, topic


def _rewrite_stock_request_as_skill_command(user_input: str) -> tuple[str, Optional[str]]:
    """Intercept natural-language stock requests and rewrite to /run_skill live_stocks."""
    if not user_input.strip() or user_input.strip().lower().startswith("/run_skill "):
        return user_input, None

    meta_phrases = ["help me create", "create a prompt", "how do i ask", "help me write", "make a prompt", "create this into a prompt"]
    if any(phrase in user_input.lower() for phrase in meta_phrases):
        return user_input, None

    trigger_pattern = re.compile(
        r"\b("
        r"price[s]?(?:\s+of|\s+for)?|"
        r"stock price[s]?(?:\s+of|\s+for)?|"
        r"current price(?:\s+of|\s+for)?|"
        r"ticker(?:\s+symbol)?|"
        r"quote(?:\s+for)?|"
        r"market today|"
        r"trading at|"
        r"pre[-\s]?market|"
        r"after[-\s]?hours|"
        r"how is .* stock doing|"
        r"how are .* stocks doing"
        r")\b",
        flags=re.IGNORECASE,
    )
    if not trigger_pattern.search(user_input):
        return user_input, None

    company_to_ticker = {
        "google": "GOOG",
        "alphabet": "GOOG",
        "apple": "AAPL",
        "microsoft": "MSFT",
        "amazon": "AMZN",
        "meta": "META",
        "facebook": "META",
        "nvidia": "NVDA",
        "tesla": "TSLA",
        "netflix": "NFLX",
    }

    known_ticker_aliases = {symbol.lower(): symbol for symbol in company_to_ticker.values()}
    known_ticker_aliases.update(
        {
            "spy": "SPY",
            "qqq": "QQQ",
            "dia": "DIA",
            "iwm": "IWM",
            "vti": "VTI",
            "voo": "VOO",
        }
    )

    words = re.findall(r"\b[A-Za-z]+\b", user_input)
    dollar_prefixed_symbols = re.findall(r"\$([A-Za-z]{1,5})\b", user_input)
    found_tickers = []

    for symbol in dollar_prefixed_symbols:
        ticker = symbol.upper()
        if ticker not in found_tickers:
            found_tickers.append(ticker)
    
    for word in words:
        w_low = word.lower()
        if w_low in company_to_ticker:
            ticker = company_to_ticker[w_low]
            if ticker not in found_tickers:
                found_tickers.append(ticker)
        elif w_low in known_ticker_aliases:
            ticker = known_ticker_aliases[w_low]
            if ticker not in found_tickers:
                found_tickers.append(ticker)
        elif word.isupper() and 1 <= len(word) <= 5:
            if word not in found_tickers:
                found_tickers.append(word)

    if not found_tickers:
        explicit_ticker_pattern = re.compile(
            r"\b(?:"
            r"price(?:s)?(?:\s+of|\s+for)?|"
            r"stock price(?:s)?(?:\s+of|\s+for)?|"
            r"current price(?:\s+of|\s+for)?|"
            r"quote(?:\s+for)?|"
            r"ticker(?:\s+symbol)?(?:\s+for)?|"
            r"trading at|"
            r"market today(?:\s+for)?"
            r")\s+\$?([A-Za-z]{1,5})\b",
            flags=re.IGNORECASE,
        )
        ticker_match = explicit_ticker_pattern.search(user_input)
        if ticker_match:
            ticker = ticker_match.group(1).upper()
            found_tickers.append(ticker)
        else:
            fallback_ticker_pattern = re.compile(r"\b\$?([A-Z]{1,5})\b")
            fallback_match = fallback_ticker_pattern.search(user_input)
            if fallback_match:
                ticker = fallback_match.group(1).upper()
                found_tickers.append(ticker)

    if not found_tickers:
        return user_input, None

    ticker_str = ",".join(found_tickers)
    rewritten = f"/run_skill live_stocks {json.dumps({'ticker': ticker_str}, ensure_ascii=False)}"
    return rewritten, ticker_str


def _rewrite_read_page_request_as_skill_command(user_input: str) -> tuple[str, Optional[str]]:
    """Intercept URL-reading prompts and rewrite to /run_skill read_page."""
    stripped = user_input.strip()
    if not stripped or stripped.lower().startswith("/run_skill "):
        return user_input, None

    url_match = re.search(r"https?://[^\s]+", user_input, flags=re.IGNORECASE)
    if not url_match:
        return user_input, None

    lowered = user_input.lower()
    read_markers = (
        "read this",
        "read this article",
        "summarize",
        "summary",
        "main arguments",
        "what does this article say",
        "tell me",
    )
    if not any(marker in lowered for marker in read_markers):
        return user_input, None

    url = url_match.group(0).rstrip(').,!?"\'')
    rewritten = f"/run_skill read_page {json.dumps({'url': url}, ensure_ascii=False)}"
    return rewritten, url


def _rewrite_task_request_as_skill_command(user_input: str) -> tuple[str, Optional[str]]:
    """Intercept natural-language task requests and rewrite to /run_skill task_manager."""
    lowered = user_input.strip().lower()
    if not lowered or lowered.startswith("/run_skill "):
        return user_input, None

    add_match = re.search(
        r"\b(?:add task|remind me to|add to my to-?do list)\s+(.+)",
        user_input,
        flags=re.IGNORECASE,
    )
    if add_match:
        task = add_match.group(1).strip().strip("?.!,\"'")
        if task:
            rewritten = f"/run_skill task_manager {json.dumps({'action': 'add', 'task': task}, ensure_ascii=False)}"
            return rewritten, "add"

    complete_match = re.search(
        r"\b(?:complete task|finish task|mark task)\s+(.+?)(?:\s+as\s+(?:done|complete))?$",
        user_input,
        flags=re.IGNORECASE,
    )
    if complete_match:
        task_ref = complete_match.group(1).strip().strip("?.!,\"'")
        if task_ref:
            rewritten = f"/run_skill task_manager {json.dumps({'action': 'complete', 'task': task_ref}, ensure_ascii=False)}"
            return rewritten, "complete"

    if any(
        phrase in lowered
        for phrase in {
            "list my tasks",
            "what are my tasks",
            "show my to-do list",
            "show my todo list",
            "what is on my agenda",
        }
    ):
        rewritten = f"/run_skill task_manager {json.dumps({'action': 'list'}, ensure_ascii=False)}"
        return rewritten, "list"

    return user_input, None


def _rewrite_research_request_as_skill_command(user_input: str) -> tuple[str, Optional[str]]:
    """Intercept deep research requests and rewrite to /run_skill research_agent."""
    stripped = user_input.strip()
    if not stripped or stripped.lower().startswith("/run_skill "):
        return user_input, None

    match = re.search(
        r"\b(?:"
        r"(?:do\s+)?(?:a\s+)?deep\s+research(?:\s+dive)?"
        r"|(?:do\s+)?(?:a\s+)?research\s+report"
        r"|(?:do\s+)?(?:a\s+)?deep\s+dive"
        r")(?:\s+(?:on|for))?\s+(.+)",
        user_input,
        flags=re.IGNORECASE,
    )
    if not match:
        return user_input, None

    topic = match.group(1).strip().strip("?.!,\"'")
    if not topic:
        return user_input, None

    rewritten = f"/run_skill research_agent {json.dumps({'topic': topic}, ensure_ascii=False)}"
    return rewritten, topic


def _rewrite_logic_request_as_skill_command(user_input: str) -> tuple[str, Optional[str]]:
    """Intercept logic-audit prompts and rewrite to /run_skill logic_verifier."""
    stripped = user_input.strip()
    if not stripped or stripped.lower().startswith("/run_skill "):
        return user_input, None

    match = re.search(
        r"\b(?:verify logic for|audit claim|check logic on|check for hallucinations in)\s+(.+)",
        user_input,
        flags=re.IGNORECASE,
    )
    if not match:
        return user_input, None

    statement = match.group(1).strip().strip("?.!,\"'")
    if not statement:
        return user_input, None

    rewritten = f"/run_skill logic_verifier {json.dumps({'statement': statement}, ensure_ascii=False)}"
    return rewritten, statement


def _rewrite_pattern_request_as_skill_command(user_input: str) -> tuple[str, Optional[str]]:
    """Intercept pattern self-audit prompts and rewrite to /run_skill pattern_predictor."""
    lowered = user_input.strip().lower()
    if not lowered or lowered.startswith("/run_skill "):
        return user_input, None

    if any(
        phrase in lowered
        for phrase in {
            "what are my patterns",
            "predict my behavior",
            "what do i use you for most",
        }
    ):
        rewritten = f"/run_skill pattern_predictor {json.dumps({}, ensure_ascii=False)}"
        return rewritten, "predict"

    return user_input, None


def _rewrite_perspective_request_as_skill_command(user_input: str) -> tuple[str, Optional[str]]:
    """Intercept multi-perspective analysis requests and rewrite to /run_skill perspective_analyzer."""
    stripped = user_input.strip()
    if not stripped or stripped.lower().startswith("/run_skill "):
        return user_input, None

    def _coerce_count(raw_value: Optional[str]) -> Optional[int]:
        if raw_value is None:
            return None
        try:
            parsed = int(raw_value)
        except (TypeError, ValueError):
            return None
        return max(2, min(5, parsed))

    primary_match = re.search(
        r"\b(?:analyze|look at|evaluate|debate|assess|review)\s+(.+?)\s+from\s+(?:(\d+)\s+)?(?:perspectives?|angles?|viewpoints?)\b",
        user_input,
        flags=re.IGNORECASE,
    )
    if primary_match:
        topic = primary_match.group(1).strip().strip("?.!,\"'")
        if topic:
            args: Dict[str, Any] = {"topic": topic}
            count = _coerce_count(primary_match.group(2))
            if count is not None:
                args["count"] = count
            rewritten = f"/run_skill perspective_analyzer {json.dumps(args, ensure_ascii=False)}"
            return rewritten, topic

    count_first_match = re.search(
        r"\b(?:give|show|provide)\s+me\s+(?:(\d+)\s+)?(?:perspectives?|angles?|viewpoints?)\s+(?:on|for|about)\s+(.+)",
        user_input,
        flags=re.IGNORECASE,
    )
    if count_first_match:
        topic = count_first_match.group(2).strip().strip("?.!,\"'")
        if topic:
            args = {"topic": topic}
            count = _coerce_count(count_first_match.group(1))
            if count is not None:
                args["count"] = count
            rewritten = f"/run_skill perspective_analyzer {json.dumps(args, ensure_ascii=False)}"
            return rewritten, topic

    alt_match = re.search(
        r"\b(?:analyze|explore|evaluate|debate|assess)\s+(?:multiple|different|various)\s+(?:perspectives?|angles?|viewpoints?)\s+(?:on|for|about)\s+(.+)",
        user_input,
        flags=re.IGNORECASE,
    )
    if alt_match:
        topic = alt_match.group(1).strip().strip("?.!,\"'")
        if topic:
            rewritten = f"/run_skill perspective_analyzer {json.dumps({'topic': topic}, ensure_ascii=False)}"
            return rewritten, topic

    return user_input, None


def _rewrite_workflow_request_as_skill_command(user_input: str) -> tuple[str, Optional[str]]:
    """Intercept workflow requests and rewrite to /run_skill workflow_runner."""
    stripped = user_input.strip()
    if not stripped or stripped.lower().startswith("/run_skill "):
        return user_input, None

    # Match patterns like:
    # - "run workflow comprehensive_analysis"
    # - "execute workflow market_analysis"
    # - "/workflow market_analysis"
    workflow_match = re.search(
        r"\b(?:run|execute|trigger|start|launch)\s+(?:workflow|macro|orchestration)\s+(\w+)",
        user_input,
        flags=re.IGNORECASE,
    )
    
    if workflow_match:
        workflow_name = workflow_match.group(1).strip().lower()
        if workflow_name:
            # Check if workflow exists in manifest
            known_workflows = {"comprehensive_analysis", "market_analysis"}
            if workflow_name in known_workflows:
                args = {"workflow": workflow_name}
                rewritten = f"/run_skill workflow_runner {json.dumps(args, ensure_ascii=False)}"
                return rewritten, workflow_name
            else:
                return (
                    f"Unknown workflow: '{workflow_name}'. Available: comprehensive_analysis, market_analysis",
                    None
                )
    
    # Also match /workflow shorthand
    shorthand_match = re.match(r"/workflow\s+(\w+)(?:\s+(.*))?$", stripped, re.IGNORECASE)
    if shorthand_match:
        workflow_name = shorthand_match.group(1).strip().lower()
        params_str = shorthand_match.group(2) or ""
        
        known_workflows = {"comprehensive_analysis", "market_analysis"}
        if workflow_name in known_workflows:
            args: Dict[str, Any] = {"workflow": workflow_name}
            
            # Try to parse params as JSON if provided
            if params_str.strip():
                try:
                    params = json.loads(params_str)
                    if isinstance(params, dict):
                        args["params"] = params
                except json.JSONDecodeError:
                    pass
            
            rewritten = f"/run_skill workflow_runner {json.dumps(args, ensure_ascii=False)}"
            return rewritten, workflow_name
        else:
            return (
                f"Unknown workflow: '{workflow_name}'. Available: comprehensive_analysis, market_analysis",
                None
            )
    
    return user_input, None


def _rewrite_game_request_as_skill_command(
    user_input: str,
    memory_manager: Optional["MemoryManager"] = None,
) -> tuple[str, Optional[str]]:
    """Intercept requests for games and rewrite to game skills or list options."""
    lowered = user_input.strip().lower()
    if not lowered or lowered.startswith("/run_skill "):
        return user_input, None

    explicit_game_options_phrases = {
        "what games",
        "play a game",
        "play game",
        "start a game",
        "lets play",
        "let's play",
        "game options",
        "list games",
    }
    contextual_option_phrases = {
        "what are my options",
        "what options do i have",
        "my options",
    }

    quiz_topic_match = re.search(
        r"\b(?:start|play)\s+(?:a\s+)?quiz(?:\s+(?:about|on|for))\s+(.+)",
        user_input,
        flags=re.IGNORECASE,
    )
    if quiz_topic_match:
        topic = quiz_topic_match.group(1).strip().strip("?.!,\"'")
        if topic:
            rewritten = f"/run_skill gen_quiz {json.dumps({'topic': topic}, ensure_ascii=False)}"
            return rewritten, "start_quiz"

    has_game_context = bool(
        memory_manager and memory_manager.has_game_followup_context()
    )
    wants_game_options = (
        any(phrase in lowered for phrase in explicit_game_options_phrases)
        or (
            has_game_context
            and any(phrase in lowered for phrase in contextual_option_phrases)
        )
    )

    if wants_game_options:
        return (
            "I can play a Quiz Game or a Fill-in-the-Blank game. Which would you prefer? "
            "You can say 'Start Quiz' or 'Start Blank'.",
            "list_games",
        )

    if any(phrase in lowered for phrase in {"start quiz", "play quiz", "quiz game"}):
        rewritten = f"/run_skill gen_quiz {json.dumps({'topic': 'general'}, ensure_ascii=False)}"
        return rewritten, "start_quiz"

    if any(phrase in lowered for phrase in {"start blank", "play blank", "fill in the blank"}):
        rewritten = (
            f"/run_skill gen_blank "
            f"{json.dumps({'sentence': 'The quick brown fox jumps over the lazy dog.'}, ensure_ascii=False)}"
        )
        return rewritten, "start_blank"

    return user_input, None


def _parse_correction_override(user_input: str) -> tuple[Optional[str], str]:
    """Parse explicit correction commands like '!cortex <query>' or '!search'."""
    stripped = user_input.strip()
    if not stripped.startswith("!"):
        return None, user_input

    command, _, remainder = stripped.partition(" ")
    target_intent = CORRECTION_COMMAND_TO_INTENT.get(command.lower())
    if target_intent is None:
        return None, user_input

    return target_intent, remainder.strip()


def _parse_save_skill_command(user_input: str) -> tuple[Optional[str], Optional[str], Optional[str]]:
    parts = user_input.strip().split(maxsplit=2)
    if len(parts) < 3:
        return None, None, "Usage: /save_skill <name> <description>"

    skill_name = parts[1].strip()
    description = parts[2].strip()
    if not skill_name:
        return None, None, "Skill name is required. Usage: /save_skill <name> <description>"
    if not description:
        return None, None, "Skill description is required. Usage: /save_skill <name> <description>"

    return skill_name, description, None


def _parse_run_skill_command(user_input: str) -> tuple[Optional[str], Dict[str, Any], Optional[str]]:
    parts = user_input.strip().split(maxsplit=2)
    if len(parts) < 2:
        return None, {}, "Usage: /run_skill <name> <args_json>"

    skill_name = parts[1].strip()
    if not skill_name:
        return None, {}, "Skill name is required. Usage: /run_skill <name> <args_json>"

    if len(parts) == 2:
        return skill_name, {}, None

    raw_args = parts[2].strip()
    if not raw_args:
        return skill_name, {}, None

    try:
        parsed = json.loads(raw_args)
    except json.JSONDecodeError as exc:
        pointer_padding = " " * max(0, int(exc.colno) - 1)
        pointer_line = f"{pointer_padding}^"
        return None, {}, (
            "Invalid JSON syntax for /run_skill args. "
            f"{exc.msg} (line {exc.lineno}, column {exc.colno}).\n"
            f"Payload: {raw_args}\n"
            f"         {pointer_line}\n"
            "Example: /run_skill research_agent {\"topic\": \"astrology\"}"
        )

    if not isinstance(parsed, dict):
        return None, {}, "Skill args must be a JSON object."

    return skill_name, cast(Dict[str, Any], parsed), None





def _rewrite_generic_skill_by_name(user_input: str) -> tuple[str, Optional[str]]:
    """Generic rewrite for when the user mentions a skill name explicitly."""
    stripped = user_input.strip()
    if not stripped or stripped.lower().startswith("/run_skill "):
        return user_input, None

    try:
        from skill_factory import get_manifest_snapshot
        manifest = get_manifest_snapshot()
    except (ImportError, OSError):
        return user_input, None

    if not manifest:
        return user_input, None

    lowered_input = stripped.lower()
    for skill_name in manifest.keys():
        # Match name as a word, allowing spaces/dashes/underscores in input to map to underscores
        pattern_str = r"\b" + re.escape(skill_name).replace(r"\_", r"[\s_-]?").replace("_", r"[\s_-]?") + r"\b"
        if re.search(pattern_str, lowered_input):
            # Extract JSON-like args if present
            json_match = re.search(r"\{.*\}", stripped)
            args_dict = {}
            if json_match:
                try:
                    args_dict = json.loads(json_match.group(0))
                except json.JSONDecodeError:
                    pass
            
            # Smart default arguments based on skill expectations
            if not args_dict:
                # URL check
                url_match = re.search(r"https?://[^\s]+", stripped)
                if url_match:
                    args_dict["url"] = url_match.group(0).rstrip(').,!?"\'')

                # Ticker check for live_stocks or financial_auditor
                if skill_name in {"live_stocks", "financial_auditor"}:
                    tickers = []
                    dollar_tickers = re.findall(r"\$([A-Za-z]{1,5})\b", stripped)
                    for sym in dollar_tickers:
                        if sym.upper() not in tickers:
                            tickers.append(sym.upper())
                    
                    # Look for other potential ticker symbols
                    words = re.findall(r"\b[A-Z]{1,5}\b", stripped)
                    for w in words:
                        if w not in tickers:
                            tickers.append(w)
                            
                    # Fallback to lowercase check if uppercase not found
                    if not tickers:
                        common_companies = {"google": "GOOG", "apple": "AAPL", "microsoft": "MSFT", "amazon": "AMZN", "meta": "META", "nvidia": "NVDA", "tesla": "TSLA"}
                        for word in re.findall(r"\b[a-zA-Z]{1,5}\b", stripped):
                            w_low = word.lower()
                            if w_low in common_companies:
                                tickers.append(common_companies[w_low])
                    
                    if tickers:
                        args_dict["ticker"] = ",".join(tickers)

                # Topic check for research_agent, perspective_analyzer, live_news, gen_quiz
                if skill_name in {"research_agent", "perspective_analyzer", "live_news", "gen_quiz"}:
                    topic_match = re.search(r"\b(?:on|about|for|topic)\s+(.+)", stripped, re.IGNORECASE)
                    if topic_match:
                        raw_topic = topic_match.group(1).strip().strip("?.!,\"'")
                        args_dict["topic"] = raw_topic
                    else:
                        skill_match = re.search(r"\b" + re.escape(skill_name.replace("_", r"[\s_-]?")) + r"\b\s+(.+)", lowered_input)
                        if skill_match:
                            args_dict["topic"] = skill_match.group(1).strip().strip("?.!,\"'")

            rewritten = f"/run_skill {skill_name} {json.dumps(args_dict, ensure_ascii=False)}"
            return rewritten, skill_name

    return user_input, None


def _rewrite_domain_cortex_override(user_input: str) -> tuple[str, Optional[str]]:
    """Intercept queries about personal domains and force Cortex DB retrieval."""
    stripped = user_input.strip()
    if not stripped or stripped.startswith("!") or stripped.startswith("/"):
        return user_input, None

    # Define personal domains that live exclusively in the local Cortex DB
    personal_domains = [
        "astrology", 
        "journal", 
        "personal projects",
        "trip notes",
        "maiden flight"
    ]
    
    lowered_input = stripped.lower()
    for domain in personal_domains:
        if re.search(rf"\b{domain}\b", lowered_input):
            # Force the !cortex override
            return f"!cortex {stripped}", f"[SYSTEM] Auto-routing personal domain '{domain}' to query_cortex."

    return user_input, None


def _rewrite_explicit_web_search(user_input: str) -> tuple[str, Optional[str]]:
    """Intercept generic web search commands and implicit real-time queries."""
    stripped = user_input.strip()
    if not stripped or stripped.startswith("!") or stripped.startswith("/"):
        return user_input, None

    # 1. Matches explicit search commands: "look up X", "search for X", "google X"
    explicit_match = re.search(
        r"^(?:please\s+)?(?:search(?:ing)?(?:\s+the\s+web)?(?:\s+for)?|look(?:ing)?(?:\s+up)?(?:\s+for)?|google|find\s+(?:info\s+)?(?:on|about))\s+(.+)",
        stripped,
        flags=re.IGNORECASE,
    )
    if explicit_match:
        query = explicit_match.group(1).strip()
        if query:
            return f"!search {query}", f"[SYSTEM] Auto-routing explicit search request to web_search (Query: '{query}')"

    # 2. Matches implicit real-time knowledge questions: "who won", "most recent", "latest"
    realtime_match = re.search(
        r"\b(who won|most recent|latest|current status of|update on)\b",
        stripped,
        flags=re.IGNORECASE,
    )
    if realtime_match:
        # Leverage the override to force the tool execution loop
        return f"!search {stripped}", "[SYSTEM] Auto-routing real-time knowledge query to web_search."

    return user_input, None


def process_user_input(user_msg: str, memory_manager: Optional[Any] = None) -> Tuple[str, Optional[str]]:
    """
    Facade pattern to sequentially apply all natural language interceptors.
    Returns: (Rewritten User Message, Optional System Log to print)
    """
    # --- GLOBAL META-PROMPT BYPASS ---
    meta_phrases = [
        "help me create", "create a prompt", "how do i ask", "help me write", 
        "make a prompt", "create this into a prompt", "help me with this prompt",
        "turn this into a prompt"
    ]
    if any(phrase in user_msg.lower() for phrase in meta_phrases):
        return user_msg, None

    # 0.4 Check Personal Domain Cortex Override
    new_msg, cortex_log = _rewrite_domain_cortex_override(user_msg)
    if cortex_log: return new_msg, cortex_log

    # 0.5 Check Explicit Web Search
    new_msg, search_log = _rewrite_explicit_web_search(user_msg)
    if search_log: return new_msg, search_log

    # 1. Check News
    new_msg, topic = _rewrite_news_request_as_skill_command(user_msg)
    if topic: return new_msg, f"[SYSTEM] Auto-routing news request to live_news skill (Topic: '{topic}')"

    # 2. Check Stocks
    new_msg, ticker = _rewrite_stock_request_as_skill_command(user_msg)
    if ticker: return new_msg, f"[SYSTEM] Auto-routing stock request to live_stocks skill (Ticker: '{ticker}')"

    # 3. Check Page Reading
    new_msg, url = _rewrite_read_page_request_as_skill_command(user_msg)
    if url: return new_msg, f"[SYSTEM] Auto-routing page-read request to read_page skill (URL: '{url}')"

    # 4. Check Tasks
    new_msg, action = _rewrite_task_request_as_skill_command(user_msg)
    if action: return new_msg, f"[SYSTEM] Auto-routing task request to task_manager skill (Action: '{action}')"

    # 5. Check Deep Research
    new_msg, topic = _rewrite_research_request_as_skill_command(user_msg)
    if topic: return new_msg, f"[SYSTEM] Auto-routing deep research request to research_agent skill (Topic: '{topic}')"

    # 6. Check Logic Audits
    new_msg, statement = _rewrite_logic_request_as_skill_command(user_msg)
    if statement: return new_msg, "[SYSTEM] Auto-routing logic audit request to logic_verifier skill."

    # 7. Check Perspective Analysis
    new_msg, topic = _rewrite_perspective_request_as_skill_command(user_msg)
    if topic: return new_msg, f"[SYSTEM] Auto-routing multi-perspective analysis to perspective_analyzer skill (Topic: '{topic}')"

    # 8. Check Pattern Predictions
    new_msg, trigger = _rewrite_pattern_request_as_skill_command(user_msg)
    if trigger: return new_msg, "[SYSTEM] Auto-routing behavior self-audit request to pattern_predictor skill."

    # 9. Check Workflows
    new_msg, workflow = _rewrite_workflow_request_as_skill_command(user_msg)
    if workflow: return new_msg, f"[SYSTEM] Auto-routing workflow orchestration to workflow_runner skill (Workflow: '{workflow}')"

    # 9.5 Generic skill by name check
    new_msg, skill_name = _rewrite_generic_skill_by_name(user_msg)
    if skill_name: return new_msg, f"[SYSTEM] Auto-routing request to custom skill '{skill_name}' by name."

    # 10. Check Games
    new_msg, game_action = _rewrite_game_request_as_skill_command(user_msg, memory_manager)
    if game_action == "start_quiz":
        return new_msg, "[SYSTEM] Auto-routing game request to gen_quiz skill."
    elif game_action == "start_blank":
        return new_msg, "[SYSTEM] Auto-routing game request to gen_blank skill."
    elif game_action == "list_games":
        return new_msg, "__GAME_LIST_TRIGGER__"

    return user_msg, None
