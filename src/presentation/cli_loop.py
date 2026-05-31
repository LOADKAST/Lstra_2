from application.intent_router import (
    chat_with_bot,
    semantic_route,
    _infer_vibe_from_text,
    _build_deterministic_web_reply,
    handle_system_command,
    generate_plan,
    perform_web_search,
    generate_python_code,
    run_python_tool,
    extract_dag_params,
)
import json
import re
import subprocess
import sys
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple, cast

from application.dag_executor import DynamicDAGExecutor
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import os
import sys
from pathlib import Path

# Enforce explicit workspace root inside sys.path
WORKSPACE_ROOT = str(Path(__file__).parent.resolve())
if WORKSPACE_ROOT not in sys.path:
    sys.path.insert(0, os.path.join(WORKSPACE_ROOT, "src"))

from domain.memory import MemoryManager

from presentation.nlp_parser import (
    process_user_input,
    _parse_correction_override,
    _parse_save_skill_command,
    _parse_run_skill_command,
)

from infrastructure.cortex_db import CortexDB
from application.dream_monitor import DreamMonitor, load_ledger_entries, save_ledger_entries
from domain.routing import (
    CORRECTION_COMMAND_TO_INTENT,
    DEFAULT_EVENTS_PATH,
    append_routing_event,
    compute_intent_bias,
    load_source_tags,
    load_weights,
    mark_last_routing_event_correction,
)
from skill_factory import (
    ensure_skill_store,
    get_manifest_snapshot as get_skills_manifest_snapshot,
    list_skills as list_custom_skills,
    run_skill as run_custom_skill,
    save_skill as save_custom_skill,
)
from skill_context import create_session
from engines.web_engine import WebEngine, NO_GROUNDED_WEB_RESULTS
from infrastructure.llm_client import client, OpenAIError, OPENAI_TIMEOUT_SECONDS
from openai.types.chat import ChatCompletionMessageParam



LAST_GENERATED_CODE = ""


def _stream_response(response_stream) -> str:
    print("[SYSTEM] Routing prompt to local inference engine...")
    full_reply = ""
    started_thinking = False
    printed_bot_prefix = False
    
    for chunk in response_stream:
        if chunk == "\x00":
            if not started_thinking:
                print("Thinking", end="", flush=True)
                started_thinking = True
            print(".", end="", flush=True)
        else:
            if started_thinking:
                print() # newline after Thinking...
                started_thinking = False
            if not printed_bot_prefix:
                print("Bot: ", end="", flush=True)
                printed_bot_prefix = True
            print(chunk, end="", flush=True)
            full_reply += chunk
            
    if not printed_bot_prefix and full_reply == "":
        if started_thinking:
            print()
        print("Bot: (No response returned.)")
        full_reply = "(No response returned.)"
    else:
        print("\n")
        
    return full_reply


def _log_routing_event(
    user_query: str,
    selected_intent: str,
    final_intent_used: str,
    *,
    success_detected: bool = False,
) -> None:
    try:
        payload: Dict[str, Any] = {
            "user_query": user_query,
            "selected_intent": selected_intent,
            "final_intent_used": final_intent_used,
            "correction_detected": False,
            "correction_target": None,
        }
        if success_detected:
            payload["success_detected"] = True
        append_routing_event(**payload)
    except (OSError, TypeError, ValueError):
        # Telemetry must never break the chat loop.
        pass


def _count_pending_routing_events() -> int:
    try:
        if not DEFAULT_EVENTS_PATH.exists():
            return 0
        return sum(1 for line in DEFAULT_EVENTS_PATH.read_text(encoding="utf-8").splitlines() if line.strip())
    except OSError:
        return 0


def _format_weights_diagnostics(max_items: int = 8) -> str:
    payload = load_weights()
    entries = payload.get("entries", {}) if isinstance(payload, dict) else {}
    if not isinstance(entries, dict):
        entries = {}

    sorted_entries = sorted(
        [item for item in entries.items() if isinstance(item[0], str) and isinstance(item[1], dict)],
        key=lambda kv: (
            float(kv[1].get("weight", 0.0)),
            int(kv[1].get("evidence_count", 0)),
            len(kv[0].split(" ")),
        ),
        reverse=True,
    )

    last_stats = payload.get("last_cycle_stats", {}) if isinstance(payload, dict) else {}
    if not isinstance(last_stats, dict):
        last_stats = {}

    lines = ["--- WEIGHT MATRIX STATUS ---"]
    lines.append(f"entries: {len(entries)}")
    lines.append(f"updated_at: {payload.get('updated_at', 'n/a') if isinstance(payload, dict) else 'n/a'}")
    lines.append(f"pending_telemetry_events: {_count_pending_routing_events()}")
    lines.append(
        "last_cycle: "
        f"processed={int(last_stats.get('processed_events', 0))}, "
        f"positive={int(last_stats.get('positive_updates', 0))}, "
        f"negative={int(last_stats.get('negative_updates', 0))}, "
        f"boosted={int(last_stats.get('boosted_updates', 0))}, "
        f"purged={int(last_stats.get('purged_entries', 0))}, "
        f"at={str(last_stats.get('last_processed_at', 'n/a') or 'n/a')}"
    )

    if not sorted_entries:
        lines.append("top_phrases: (none)")
        return "\n".join(lines)

    lines.append("top_phrases:")
    for idx, (phrase, entry) in enumerate(sorted_entries[:max_items], start=1):
        lines.append(
            f"  {idx}. {phrase} -> {entry.get('target_intent', 'unknown')} "
            f"(w={float(entry.get('weight', 0.0)):.3f}, "
            f"ev={int(entry.get('evidence_count', 0))}, "
            f"src={entry.get('source', 'unknown')})"
        )

    return "\n".join(lines)


def _format_cortex_diagnostics(cortex: CortexDB, max_items: int = 8) -> str:
    try:
        chunk_count = int(cortex.collection.count())
    except (TypeError, ValueError, RuntimeError):
        chunk_count = -1

    manifest = cortex.get_manifest_snapshot()
    if not isinstance(manifest, dict):
        manifest = {}

    source_tags = load_source_tags(cortex.source_tags_path)
    if not isinstance(source_tags, dict):
        source_tags = {}

    tracked_files = sorted(manifest.keys())
    lines = ["--- CORTEX STATUS ---"]
    lines.append(f"store_path: {cortex.store_path}")
    lines.append(f"manifest_path: {cortex.manifest_path}")
    lines.append(f"source_tags_path: {cortex.source_tags_path}")
    lines.append(f"chunks_indexed: {chunk_count if chunk_count >= 0 else 'unknown'}")
    lines.append(f"tracked_files: {len(tracked_files)}")
    lines.append(f"tagged_sources: {len(source_tags)}")

    if tracked_files:
        lines.append("tracked_file_sample:")
        for idx, filename in enumerate(tracked_files[:max_items], start=1):
            lines.append(f"  {idx}. {filename}")
    else:
        lines.append("tracked_file_sample: (none)")

    return "\n".join(lines)


def _extract_requested_top_count(user_query: str, default: int = 10) -> int:
    match = re.search(r"\btop\s+(\d{1,2})\b", user_query.lower())
    if not match:
        return default

    try:
        requested = int(match.group(1))
    except (TypeError, ValueError):
        return default

    return max(3, min(20, requested))


def _is_ranked_list_request(user_query: str) -> bool:
    lowered = user_query.lower()
    return bool(
        re.search(r"\btop\s+\d+\b", lowered)
        or "rank" in lowered
        or "ranking" in lowered
        or "best" in lowered
    )


def _is_opinion_request(user_query: str) -> bool:
    lowered = user_query.lower()
    markers = (
        "opinion",
        "opinon",
        "what do you think",
        "thoughts",
        "your take",
        "your view",
    )
    return any(marker in lowered for marker in markers)


def _is_stock_analysis_request(user_query: str) -> bool:
    lowered = user_query.lower()
    analysis_markers = (
        "prediction",
        "predictions",
        "predict",
        "prodiction",   # Catch the typo!
        "prodictions",  # Catch the plural typo!
        "predection",   # Catch common misspelling
        "predections",  # Catch plural common misspelling
        "forecast",
        "outlook",
        "analysis",
        "analyze",
        "opinion",
        "opinon",       # You already had this typo caught!
        "sentiment",
        "trend",
        "target",
        "review",       # Added based on your prompt "Review the stock prices..."
    )
    return any(marker in lowered for marker in analysis_markers)


def _extract_candidate_titles_from_web_payload(web_payload: str, max_titles: int = 20) -> List[str]:
    candidates: List[str] = []
    seen: Set[str] = set()

    disallowed_substrings = {
        "top ",
        "movie and film review",
        "movie and film reviews",
        "fast film reviews",
        "what to watch",
        "uncategorized",
        "categories",
        "page extract",
        "source:",
    }

    def _add_candidate(raw_value: str) -> None:
        candidate = raw_value.strip().strip(".,;:-—–()[]{}\"'")
        candidate = re.sub(r"\s+", " ", candidate)
        if not candidate:
            return

        lowered_candidate = candidate.lower()
        if any(token in lowered_candidate for token in disallowed_substrings):
            return

        if len(candidate) < 2 or len(candidate) > 70:
            return

        words = candidate.split()
        if len(words) > 9:
            return

        # Prefer title-like phrases with at least one capitalized word.
        if not any(part[:1].isupper() for part in words):
            return

        normalized = lowered_candidate
        if normalized in seen:
            return
        seen.add(normalized)
        candidates.append(candidate)

    quoted_pattern = re.compile(r"[\"“”']([^\"“”']{2,80})[\"“”']")
    italic_pattern = re.compile(r"\*([^*]{2,80})\*")
    numbered_pattern = re.compile(r"\b\d{1,2}[\.)]\s*([A-Z][A-Za-z0-9'’:&\-\s]{1,70})")
    title_case_pattern = re.compile(r"\b([A-Z][A-Za-z0-9'’:&\-]+(?:\s+[A-Z][A-Za-z0-9'’:&\-]+){1,5})\b")

    for pattern in (quoted_pattern, italic_pattern, numbered_pattern, title_case_pattern):
        for match in pattern.finditer(web_payload):
            _add_candidate(match.group(1))
            if len(candidates) >= max_titles:
                return candidates

    return candidates


def _build_ranked_web_opinion_reply(observations: List[str], user_query: str) -> Optional[str]:
    if not observations:
        return None

    if not (_is_ranked_list_request(user_query) and _is_opinion_request(user_query)):
        return None

    web_payloads: List[str] = []
    for observation in observations:
        if not observation.startswith("Web search:\n"):
            continue
        payload = observation[len("Web search:\n") :].strip()
        if payload and not payload.startswith(NO_GROUNDED_WEB_RESULTS):
            web_payloads.append(payload)

    if not web_payloads:
        return None

    latest_payload = web_payloads[-1]
    requested_count = _extract_requested_top_count(user_query)
    extracted_titles = _extract_candidate_titles_from_web_payload(
        latest_payload,
        max_titles=max(requested_count * 2, 12),
    )

    source_urls = re.findall(r"^\s*Source:\s*(\S+)", latest_payload, flags=re.MULTILINE)

    if not extracted_titles:
        lines = [
            "I found grounded sources, but the snippets do not expose a clean, full ranked top list yet.",
            "My opinion: rankings like this vary a lot by publication, so the fairest approach is to anchor on one source and then critique it.",
        ]
        if source_urls:
            lines.append("\nBest source links found:")
            for idx, url in enumerate(source_urls[:3], start=1):
                lines.append(f"{idx}. {url}")
        return "\n".join(lines)

    ranked_titles = extracted_titles[:requested_count]
    lines = [
        "Based on the grounded web results, here is a best-effort list (rankings vary by source):",
    ]
    lines.extend(f"{idx}. {title}" for idx, title in enumerate(ranked_titles, start=1))
    lines.append("")
    lines.append(
        "My opinion: this is a solid mix, but I’d treat the exact order as subjective—"
        "critical consensus, cultural impact, and personal taste often pull rankings in different directions."
    )

    if source_urls:
        lines.append("")
        lines.append("Sources:")
        for idx, url in enumerate(source_urls[:3], start=1):
            lines.append(f"{idx}. {url}")

    return "\n".join(lines)


def _build_observation_prompt(observations: List[str], user_query: str) -> Optional[str]:
    if not observations:
        return None

    observation_block = "\n".join(f"- {obs}" for obs in observations)

    has_grounded_web_payload = False
    has_stock_payload = False
    for observation in observations:
        if observation.startswith("Web search:\n"):
            payload = observation[len("Web search:\n") :].strip()
            if payload and not payload.startswith(NO_GROUNDED_WEB_RESULTS):
                has_grounded_web_payload = True
        if observation.startswith("Skill Output (live_stocks):") or observation.startswith("Skill Output (financial_auditor):"):
            has_stock_payload = True

    if has_grounded_web_payload and (_is_ranked_list_request(user_query) or _is_opinion_request(user_query)):
        requested_count = _extract_requested_top_count(user_query)
        return (
            "Use ONLY the grounded observations below. "
            "For ranking/list requests, extract concrete titles and provide up to "
            f"{requested_count} items. If sources differ, call it a best-effort consensus and keep caveats concise. "
            "If the evidence is partial, provide the partial list plus the strongest available sources. "
            "Do not respond with only 'Insufficient' when grounded web results are present.\n\n"
            f"{observation_block}"
        )

    if has_stock_payload and _is_stock_analysis_request(user_query):
        return (
            "Use ONLY the observed live stock data below. "
            "Provide a cautious short-term outlook per ticker with: quick snapshot, directional bias "
            "(bullish/bearish/neutral), and key risk factors. "
            "Do not fabricate numbers and do not imply guaranteed returns.\n\n"
            f"{observation_block}"
        )

    return (
        "Use the observations below to answer. "
        "If they are insufficient, say so.\n\n"
        f"{observation_block}"
    )


def run_interactive_loop():
    ensure_skill_store()
    print("=== A_BOT v3.0 (Decoupled Engine) ===")
    print("Type 'exit' to quit.\n")

    memory = MemoryManager()
    cortex = CortexDB()
    cortex.absorb_directory()  # Auto-absorb files on startup
    dream_monitor = DreamMonitor(ledger_path=memory.ledger_path)
    dream_monitor.start()
    
    # Initialize session context for skill bridging and shared data
    session_id = create_session()
    print(f"[SYSTEM] Session context initialized: {session_id}\n")
    
    max_iterations = 5
    last_user_query = ""

    while True:
        user_msg = input("You: ").strip()
        dream_monitor.update_activity()
        if not user_msg:
            continue

        memory.advance_game_followup_context()
        memory.observe_game_request(user_msg)

        synthesis_user_msg = user_msg

        # --- Presentation Layer: Natural Language Interception ---
        user_msg, system_log = process_user_input(user_msg, memory_manager=memory)

        if system_log == "__GAME_LIST_TRIGGER__":
            memory.seed_game_followup_context(3)
            print(f"Bot: {user_msg}\n")
            memory.add_message("user", synthesis_user_msg)
            memory.add_message("assistant", user_msg)
            
            # --- Application Layer: Memory Summarization Orchestration ---
            if memory.should_summarize():
                convo_text = memory.get_conversation_for_summarization()
                if convo_text:
                    system_prompt = (
                        "You are a memory summarizer. Return ONLY JSON with keys: "
                        "summary (string), key_facts (array of short strings), relations (array of objects). "
                        "Each relation object must be exactly: {\"subject\": \"...\", \"predicate\": \"...\", \"object\": \"...\"}. "
                        "Keep it concise and factual."
                    )
                    try:
                        print("[SYSTEM] Consolidating episodic memory...")
                        response = client.chat.completions.create(
                            model="local-model",
                            messages=[
                                {"role": "system", "content": system_prompt},
                                {"role": "user", "content": convo_text},
                            ],
                            temperature=0,
                            max_tokens=300,
                            response_format={"type": "json_object"},
                            timeout=OPENAI_TIMEOUT_SECONDS,
                        )
                        content_response = response.choices[0].message.content or "{}"
                        summary_data = json.loads(content_response)
                        memory.flush_to_ledger(summary_data)
                        print("[SYSTEM] Episodic ledger updated successfully.")
                    except BaseException as exc:
                        print(f"[WARNING] Episodic summarization failed: {exc}")
            continue
        elif system_log:
            print(system_log)

        forced_intent_override: Optional[str] = None
        correction_target_intent, corrected_query = _parse_correction_override(user_msg)
        if correction_target_intent is not None:
            correction_marked = mark_last_routing_event_correction(correction_target_intent)
            if correction_marked:
                print(
                    f"[WEIGHT MATRIX] Logged correction signal for previous route -> {correction_target_intent}."
                )
            else:
                print(
                    "[WEIGHT MATRIX] Correction signal received, but no prior routing event was available."
                )

            user_msg = corrected_query or last_user_query
            synthesis_user_msg = user_msg
            if not user_msg:
                print(
                    "Bot: Correction command received but no query text is available. "
                    "Try '!search <query>' or '!cortex <query>'.\n"
                )
                continue

            forced_intent_override = correction_target_intent
            print(
                f"[WEIGHT MATRIX] Forcing intent '{forced_intent_override}' "
                f"for query: {user_msg!r}"
            )

        last_user_query = synthesis_user_msg
        topic_shift = memory.observe_topic_shift(synthesis_user_msg)
        if topic_shift:
            print(
                f"[SYSTEM] Subject shifted from '{topic_shift['from']}' to '{topic_shift['to']}'."
            )

        observations: List[str] = []
        reply: Optional[str] = None
        exit_requested = False
        command_handled = False
        selected_vibe = "concise"
        previous_intent = None
        successful_tool_intent: Optional[str] = None

        for step in range(1, max_iterations + 1):
            if observations:
                observation_block = "\n".join(f"- {obs}" for obs in observations)
                routing_input = (
                    f"User query:\n{user_msg}\n\n"
                    f"Observations so far:\n{observation_block}\n\n"
                    "Available tools: web_search, memory_recall, query_cortex, run_python, deep_think, system_command. "
                    "Do you need more information, or are you ready to output casual_chat "
                    "(the final response)?"
                )
            else:
                routing_input = (
                    f"User query:\n{user_msg}\n\n"
                    "Available tools: web_search, memory_recall, query_cortex, run_python, deep_think, system_command. "
                    "Do you need more information, or are you ready to output casual_chat "
                    "(the final response)?"
                )

            if forced_intent_override is not None and step == 1:
                route = {
                    "intent": forced_intent_override,
                    "vibe": _infer_vibe_from_text(user_msg),
                    "confidence": 1.0,
                    "reason": "User correction override",
                }
            else:
                route = semantic_route(
                    routing_input,
                    game_context_active=memory.is_game_context_active(),
                )
            route_vibe = str(route.get("vibe", "concise")).strip().lower()
            if route_vibe not in {"technical", "creative", "concise"}:
                route_vibe = "concise"
            if step == 1:
                selected_vibe = route_vibe
            print(
                f"[ROUTER] step={step} intent={route['intent']} vibe={selected_vibe} "
                f"confidence={route.get('confidence', 'n/a')}"
            )

            # Anti-Repetition Guard
            if route["intent"] == previous_intent and route["intent"] not in {"run_python", "casual_chat"}:
                print(f"[GUARD] Router stuck in {route['intent']} loop. Forcing synthesis.")
                route["intent"] = "casual_chat"
                route["reason"] = "Anti-repetition guard triggered."
                observations.append("SYSTEM INSTRUCTION: The last tool execution failed to yield the exact required data. DO NOT guess, fabricate, or hallucinate numbers/facts. Explicitly tell the user you could not find the reliable information.")

            previous_intent = route["intent"]

            if route["intent"] == "system_command":
                result = handle_system_command(user_msg)
                if result == "__EXIT__":
                    _log_routing_event(user_msg, route["intent"], "system_command")
                    # Note: Full LLM summarization is skipped on hard exit. 
                    # State remains in memory.session_messages for next boot if persistence is added.
                    print("Bot: Goodbye!")
                    exit_requested = True
                    break
                if result == "__INGEST__":
                    cortex.absorb_directory()
                    _log_routing_event(user_msg, route["intent"], "system_command")
                    print("Bot: Cortex ingest complete.\n")
                    command_handled = True
                    break
                if result == "__WEIGHTS__":
                    _log_routing_event(user_msg, route["intent"], "system_command")
                    print(f"Bot: {_format_weights_diagnostics()}\n")
                    command_handled = True
                    break
                if result == "__CORTEX_STATUS__":
                    _log_routing_event(user_msg, route["intent"], "system_command")
                    print(f"Bot: {_format_cortex_diagnostics(cortex)}\n")
                    command_handled = True
                    break
                if result == "__GAME_OFF__":
                    memory.clear_game_context()
                    _log_routing_event(user_msg, route["intent"], "system_command")
                    print("Bot: Game mode disabled. Normal routing restored.\n")
                    command_handled = True
                    break
                if result == "__SKILLS__":
                    _log_routing_event(user_msg, route["intent"], "system_command")
                    manifest = get_skills_manifest_snapshot()
                    if manifest:
                        print(f"Bot: Skills manifest:\n{json.dumps(manifest, ensure_ascii=False, indent=2)}\n")
                    else:
                        print("Bot: Skills manifest is empty. Use /save_skill after a successful Python run.\n")
                    command_handled = True
                    break
                if result == "__SAVE_SKILL__":
                    _log_routing_event(user_msg, route["intent"], "system_command")
                    skill_name, description, parse_error = _parse_save_skill_command(user_msg)
                    if parse_error:
                        print(f"Bot: {parse_error}\n")
                    elif not LAST_GENERATED_CODE.strip():
                        print("Bot: No generated code cached yet. Run a Python task first, then save it.\n")
                    else:
                        ok, message = save_custom_skill(skill_name or "", description or "", LAST_GENERATED_CODE)
                        if ok:
                            print(f"Bot: {message}\n")
                        else:
                            print(f"Bot: {message}\n")
                    command_handled = True
                    break
                if result == "__RUN_SKILL__":
                    _log_routing_event(user_msg, route["intent"], "system_command")
                    skill_name, skill_args, parse_error = _parse_run_skill_command(user_msg)
                    if parse_error:
                        print(f"Bot: {parse_error}\n")
                        command_handled = True
                        break
                    else:
                        # Inject session_id into skill args for context sharing
                        if not skill_args:
                            skill_args = {}
                        skill_args["_session_id"] = session_id
                        
                        resolved_skill = (skill_name or "").strip().lower()
                        skill_timeout_seconds = 300 if resolved_skill in {"workflow_runner", "research_agent", "perspective_analyzer", "logic_verifier", "financial_auditor"} else 10
                        
                        # --- ADD THIS WARNING BLOCK ---
                        if resolved_skill in {"research_agent", "perspective_analyzer", "financial_auditor"}:
                            print(f"\n[SYSTEM] Executing heavy skill '{resolved_skill}' (Timeout: {skill_timeout_seconds}s).")
                            print("[SYSTEM] The reasoning engine is synthesizing data. Please wait...")
                        # ------------------------------

                        output = run_custom_skill(
                            skill_name or "",
                            skill_args,
                            timeout_seconds=skill_timeout_seconds,
                            max_output_chars=15000,
                        )
                        if resolved_skill == "workflow_runner":
                            print(f"\n[WORKFLOW EXECUTION TRACE]\n{output}\n")
                        if resolved_skill in {"gen_quiz", "gen_blank", "game_loop"}:
                            action = str(skill_args.get("action", "")).strip().lower()
                            if resolved_skill == "game_loop" and action in {"end", "stop", "quit", "off"}:
                                memory.clear_game_context()
                                print("[GAME MODE] Deactivated via game_loop action.")
                            else:
                                memory.activate_game_context(mode=resolved_skill)
                                print(f"[GAME MODE] Activated via skill '{resolved_skill}'.")
                        observations.append(
                            f"Skill Output ({skill_name or 'unknown_skill'}):\n{output}"
                        )
                    continue
                _log_routing_event(user_msg, route["intent"], "system_command")
                print(f"Bot: {result}\n")
                command_handled = True
                break

            if route["intent"] == "ask_clarification":
                clarification_message = (
                    f"I'm not entirely sure how to handle that (Confidence: {route.get('confidence', 'n/a')}). "
                    "Do you want me to search the web, read your files, write a script, or just chat about it?"
                )
                _log_routing_event(user_msg, route["intent"], "ask_clarification")
                print(f"Bot: {clarification_message}\n")
                reply = clarification_message
                break

            if route["intent"] == "memory_recall":
                facts = memory.search_episodic_memory(user_msg, limit=5)
                observations.append(f"Memory recall:\n{facts}")
                _log_routing_event(user_msg, route["intent"], "memory_recall")
                continue

            if route["intent"] == "query_cortex":
                cortex_data = cortex.query_cortex(user_msg)
                observations.append(f"Cortex Retrieval:\n{cortex_data}")
                if not cortex_data.startswith(
                    ("The Cortex is empty", "No relevant information found")
                ):
                    successful_tool_intent = "query_cortex"
                _log_routing_event(user_msg, route["intent"], "query_cortex")
                continue

            if route["intent"] == "web_search":
                web_max_results = 6 if _is_ranked_list_request(synthesis_user_msg) else 3
                web_facts = perform_web_search(user_msg, max_results=web_max_results)
                observations.append(f"Web search:\n{web_facts}")
                if web_facts.startswith(NO_GROUNDED_WEB_RESULTS):
                    observations.append(
                        "SYSTEM INSTRUCTION: Web search returned no grounded results. "
                        "Tell the user that reliable live data could not be found and do not fabricate details."
                    )
                else:
                    successful_tool_intent = "web_search"
                _log_routing_event(user_msg, route["intent"], "web_search")
                continue

            if route["intent"] == "deep_think":
                plan = generate_plan(user_msg)
                if plan:
                    observations.append(f"Execution Plan:\n{plan}")
                else:
                    observations.append("Execution Plan: (no plan generated)")
                _log_routing_event(user_msg, route["intent"], "deep_think")
                continue

            if route["intent"] == "run_python":
                max_retries = 3
                attempt = 0
                success = False
                
                while attempt < max_retries:
                    generated_code = generate_python_code(user_msg, observations)
                    if not generated_code:
                        observations.append(f"Python execution (Attempt {attempt+1}): No code generated.")
                        break
                        
                    exec_output = run_python_tool(generated_code)
                    
                    if "STDERR:" in exec_output or "Traceback" in exec_output or exec_output.startswith("Execution failed:") or "SyntaxError" in exec_output:
                        print(f"[SYSTEM] Code execution failed. Agent attempting self-correction (Attempt {attempt+1} of {max_retries})...")
                        observations.append(f"Attempt {attempt+1} failed with output:\n{exec_output}\nFix this error and generate corrected code.")
                        attempt += 1
                    else:
                        observations.append(f"Python execution output:\n{exec_output}")
                        success = True
                        break
                        
                if success:
                    successful_tool_intent = "run_python"
                _log_routing_event(user_msg, route["intent"], "run_python")
                continue

            if route["intent"] == "execute_dag":
                print("[SYSTEM] Constructing DAG execution parameters...")
                dag_params = extract_dag_params(user_msg)
                template_name = dag_params.get("template", "")
                variables = dag_params.get("variables", {})
                
                templates_path = Path("data/dag_templates.json")
                if templates_path.exists():
                    try:
                        registry = json.loads(templates_path.read_text(encoding="utf-8"))
                        if template_name in registry:
                            dag_def = registry[template_name]
                            dag_json_str = json.dumps(dag_def)
                            
                            # Inject variables (simple string replace for the variables dict)
                            for k, v in variables.items():
                                dag_json_str = dag_json_str.replace(f"{{{{{k}}}}}", str(v))
                                
                            print(f"[SYSTEM] Executing DAG template '{template_name}'...")
                            executor = DynamicDAGExecutor(session_id=str(uuid.uuid4()))
                            trace = executor.execute_graph(dag_json_str)
                            observations.append(f"DAG Execution Trace:\n{trace}")
                            successful_tool_intent = "execute_dag"
                        else:
                            observations.append(f"SYSTEM INSTRUCTION: The requested DAG template '{template_name}' was not found in the registry.")
                    except json.JSONDecodeError:
                        observations.append("SYSTEM INSTRUCTION: Failed to load dag_templates.json.")
                else:
                    observations.append("SYSTEM INSTRUCTION: dag_templates.json registry is missing.")
                _log_routing_event(user_msg, route["intent"], "execute_dag")
                continue

            if route["intent"] == "casual_chat":
                user_request_text = synthesis_user_msg or user_msg

                # 1. Deterministic Web Bypass
                deterministic_web_reply = _build_deterministic_web_reply(observations, user_request_text)
                if deterministic_web_reply is not None:
                    reply = deterministic_web_reply
                    _log_routing_event(user_msg, route["intent"], "casual_chat")
                    print(f"Bot: {reply}\n")
                    break

                ranked_web_opinion_reply = _build_ranked_web_opinion_reply(observations, user_request_text)
                if ranked_web_opinion_reply is not None:
                    reply = ranked_web_opinion_reply
                    _log_routing_event(user_msg, route["intent"], "casual_chat")
                    print(f"Bot: {reply}\n")
                    break
                
                # 2. Deterministic Skill Pass-Through
                wants_stock_analysis = _is_stock_analysis_request(user_request_text)
                skill_report_pass_through = None
                for obs in observations:
                    # Look for outputs explicitly generated by heavy reporting tools
                    if (
                        obs.startswith("Skill Output (research_agent):")
                        or obs.startswith("Skill Output (perspective_analyzer):")
                        or obs.startswith("Skill Output (financial_auditor):")
                        or obs.startswith("Skill Output (live_stocks):")
                    ):
                        if obs.startswith("Skill Output (live_stocks):") and wants_stock_analysis:
                            continue
                        payload = obs.split("):\n", 1)[-1].strip()
                        # Pass through if it successfully generated a report (ignore short errors)
                        if payload and not payload.startswith("[ERROR]") and not payload.startswith("Error:"):
                            skill_report_pass_through = payload
                            break
                            
                if skill_report_pass_through:
                    reply = skill_report_pass_through
                    _log_routing_event(user_msg, route["intent"], "casual_chat")
                    print(f"\nBot:\n{reply}\n")
                    break
                    
                # 2.5 Market-data fallback
                market_keywords = [
                    "stock",
                    "stock price",
                    "current price",
                    "ticker",
                    "quote",
                    "trading at",
                    "premarket",
                    "after-hours",
                    "market today",
                ]
                meta_keywords = ["prompt", "grammar", "spelling", "rewrite", "translate", "check"]
                
                is_market_data_request = any(keyword in user_request_text.lower() for keyword in market_keywords)
                is_meta_request = any(keyword in user_request_text.lower() for keyword in meta_keywords)

                stock_skill_outputs: List[str] = []
                for obs in observations:
                    if obs.startswith("Skill Output (live_stocks):") or obs.startswith("Skill Output (financial_auditor):"):
                        payload = obs.split("):\n", 1)[-1].strip()
                        if payload:
                            stock_skill_outputs.append(payload)

                has_valid_stock_skill_data = any(
                    not payload.startswith("[ERROR]") and not payload.startswith("Error:")
                    for payload in stock_skill_outputs
                )

                has_grounded_web_market_data = False
                for obs in observations:
                    if not obs.startswith("Web search:\n"):
                        continue
                    web_payload = obs[len("Web search:\n") :].strip()
                    if web_payload and not web_payload.startswith(NO_GROUNDED_WEB_RESULTS):
                        has_grounded_web_market_data = True
                        break

                if (
                    is_market_data_request
                    and not is_meta_request
                    and not has_valid_stock_skill_data
                    and not has_grounded_web_market_data
                ):
                    web_facts = perform_web_search(user_request_text, max_results=3)
                    observations.append(f"Web search:\n{web_facts}")
                    _log_routing_event(user_msg, "web_search", "web_search")

                    if web_facts.startswith(NO_GROUNDED_WEB_RESULTS):
                        print(
                            "Bot: [SYSTEM NOTICE] I could not fetch grounded live market data from the "
                            "configured stock skill or web fallback. Please connect a financial API key "
                            "or refine the ticker/query.\n"
                        )
                        command_handled = True
                        break

                    successful_tool_intent = "web_search"

                    deterministic_web_reply = _build_deterministic_web_reply(observations, user_request_text)
                    if deterministic_web_reply is not None:
                        reply = deterministic_web_reply
                        _log_routing_event(user_msg, route["intent"], "casual_chat")
                        print(f"Bot: {reply}\n")
                        break

                # 3. Standard LLM Synthesis (Only runs if the above are bypassed)
                observation_prompt = _build_observation_prompt(observations, user_request_text)
                # --- ADD DYNAMIC PERFORMANCE CLAMP ---
                # If it's a casual chat or real-time query, do not let a reasoning model waste VRAM thinking
                is_simple_query = (
                    not wants_stock_analysis
                    and (
                        route.get("confidence", 1.0) < 0.7
                        or any(k in user_request_text.lower() for k in ["stock", "price", "weather", "today", "current"])
                    )
                )
                
                generation_options = {}
                if is_simple_query:
                    # Let Qwen think completely without a hard cap.
                    generation_options["max_tokens"] = 4000 
                    generation_options["temperature"] = 0.1 
                elif wants_stock_analysis:
                    generation_options["max_tokens"] = 4000
                    generation_options["temperature"] = 0.2
                # --------------------------------------

                response_stream = chat_with_bot(
                    synthesis_user_msg,
                    memory_manager=memory,
                    system_context=observation_prompt,
                    vibe=selected_vibe,
                    **generation_options
                )
                reply = _stream_response(response_stream)
                _log_routing_event(user_msg, route["intent"], "casual_chat")
                break

        if exit_requested:
            break

        if command_handled:
            continue

        if reply is None:
            observation_prompt = _build_observation_prompt(observations, synthesis_user_msg)
            response_stream = chat_with_bot(
                synthesis_user_msg,
                memory_manager=memory,
                system_context=observation_prompt,
                vibe=selected_vibe,
            )
            reply = _stream_response(response_stream)

        if reply == "":
            reply = "(No response returned.)"

        if successful_tool_intent in {"web_search", "run_python", "query_cortex", "execute_dag"}:
            if reply and "insufficient" in reply.lower():
                print("[WEIGHT MATRIX] Tool yielded data, but synthesis flagged it as insufficient. No success logged.")
            else:
                _log_routing_event(
                    synthesis_user_msg,
                    successful_tool_intent,
                    successful_tool_intent,
                    success_detected=True,
                )
                print(
                    f"[WEIGHT MATRIX] Success flag queued for Dream cycle: {successful_tool_intent}"
                )

        if memory.is_game_context_active():
            memory.record_game_turn()

        memory.add_message("user", synthesis_user_msg)
        memory.add_message("assistant", reply)

        # --- Application Layer: Memory Summarization Orchestration ---
        if memory.should_summarize():
            convo_text = memory.get_conversation_for_summarization()
            if convo_text:
                system_prompt = (
                    "You are a memory summarizer. Return ONLY JSON with keys: "
                    "summary (string), key_facts (array of short strings), relations (array of objects). "
                    "Each relation object must be exactly: {\"subject\": \"...\", \"predicate\": \"...\", \"object\": \"...\"}. "
                    "Keep it concise and factual."
                )
                try:
                    print("[SYSTEM] Consolidating episodic memory...")
                    response = client.chat.completions.create(
                        model="local-model",
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": convo_text},
                        ],
                        temperature=0,
                        max_tokens=300,
                        response_format={"type": "json_object"},
                        timeout=OPENAI_TIMEOUT_SECONDS,
                    )
                    content_response = response.choices[0].message.content or "{}"
                    summary_data = json.loads(content_response)
                    
                    # Pass the structured data back down to the pure Domain entity
                    memory.flush_to_ledger(summary_data)
                    print("[SYSTEM] Episodic ledger updated successfully.")
                    
                except (OpenAIError, json.JSONDecodeError, TypeError, ValueError) as exc:
                    print(f"[WARNING] Episodic summarization failed: {exc}")
                    # In a failure state, we do not flush the ledger, allowing it to retry next turn



