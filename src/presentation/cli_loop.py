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
from infrastructure.llm_client import client, OPENAI_TIMEOUT_SECONDS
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
from infrastructure.cortex_db import CortexGraphDB

import os
import sys
from pathlib import Path

# Enforce explicit workspace root inside sys.path
WORKSPACE_ROOT = str(Path(__file__).parent.resolve())
if WORKSPACE_ROOT not in sys.path:
    sys.path.insert(0, os.path.join(WORKSPACE_ROOT, "src"))



from presentation.nlp_parser import (
    process_user_input,
    _parse_correction_override,
    _parse_save_skill_command,
    _parse_run_skill_command,
)

from application.orchestrator import OrchestratorFacade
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


def _format_cortex_diagnostics(cortex: Any, max_items: int = 8) -> str:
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
    has_cortex_payload = False
    has_substantive_cortex_payload = False
    has_dag_payload = any(obs.startswith("DAG Execution Trace:\n") for obs in observations)
    for observation in observations:
        if observation.startswith("Web search:\n"):
            payload = observation[len("Web search:\n") :].strip()
            if payload and not payload.startswith(NO_GROUNDED_WEB_RESULTS):
                has_grounded_web_payload = True
        if observation.startswith("Skill Output (live_stocks):") or observation.startswith("Skill Output (financial_auditor):"):
            has_stock_payload = True
        if observation.startswith("Cortex Retrieval:\n"):
            has_cortex_payload = True
            payload = observation[len("Cortex Retrieval:\n") :].strip()
            if payload and not _is_negative_cortex_payload(payload):
                has_substantive_cortex_payload = True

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

    if has_cortex_payload:
        if has_substantive_cortex_payload:
            return (
                "Use ONLY the local Cortex retrieval results below. "
                "Treat this as trusted internal data already retrieved from the user's local knowledge base. "
                "Do NOT claim you cannot access personal archives, local files, or private databases. "
                "If source titles are present, list them clearly before adding a short summary.\n\n"
                f"{observation_block}"
            )

        return (
            "Use ONLY the local Cortex retrieval results below. "
            "If retrieval says the graph is empty or no results were found, state that plainly and suggest ingesting/retrying.\n\n"
            f"{observation_block}"
        )

    if has_dag_payload:
        return (
            "Use the DAG Execution Trace observations below. "
            "Format the raw data into a clean, highly readable Markdown dashboard. "
            "Use bolding, bullet points, and clear sections for each dataset. "
            "Do NOT strip away formatting or summarize into a single sentence, even if instructed to be concise.\n\n"
            f"{observation_block}"
        )

    return (
        "Use the observations below to answer. "
        "If they are insufficient, say so.\n\n"
        f"{observation_block}"
    )


def _extract_latest_observation_payload(observations: List[str], prefix: str) -> Optional[str]:
    for observation in reversed(observations):
        if observation.startswith(prefix):
            payload = observation[len(prefix) :].strip()
            if payload:
                return payload
    return None


def _is_negative_cortex_payload(payload: str) -> bool:
    lowered = payload.strip().lower()
    return lowered.startswith(
        (
            "cortex graph is empty",
            "graph search failed",
            "no relevant graph nodes found",
            "nodes found, but no relationships exist",
            "the cortex is empty",
            "no relevant information found",
        )
    )


def _has_substantive_cortex_payload(observations: List[str]) -> bool:
    payload = _extract_latest_observation_payload(observations, "Cortex Retrieval:\n")
    if not payload:
        return False
    return not _is_negative_cortex_payload(payload)


def _is_access_denial_reply(reply: str) -> bool:
    lowered = reply.lower()
    denial_markers = (
        "i do not have a personal archive",
        "i don't have a personal archive",
        "i do not have access",
        "i don't have access",
        "i cannot access",
        "i can't access",
        "cannot browse external libraries",
        "knowledge is derived from training data",
        "unless provided",
    )
    return any(marker in lowered for marker in denial_markers)


def _should_override_denial_with_observations(reply: str, observations: List[str]) -> bool:
    if not reply:
        return False
    if not _is_access_denial_reply(reply):
        return False
    return _has_substantive_cortex_payload(observations)


def _build_empty_synthesis_fallback(observations: List[str], user_query: str) -> Optional[str]:
    if not observations:
        return None

    ranked_reply = _build_ranked_web_opinion_reply(observations, user_query)
    if ranked_reply:
        return ranked_reply

    deterministic_web_reply = _build_deterministic_web_reply(observations, user_query)
    if deterministic_web_reply:
        return deterministic_web_reply

    cortex_payload = _extract_latest_observation_payload(observations, "Cortex Retrieval:\n")
    if cortex_payload:
        if _is_negative_cortex_payload(cortex_payload):
            return cortex_payload
        return f"I found this in your local Cortex knowledge base:\n\n{cortex_payload}"

    memory_payload = _extract_latest_observation_payload(observations, "Memory recall:\n")
    if memory_payload:
        return f"Here is what I could recall:\n\n{memory_payload}"

    python_payload = _extract_latest_observation_payload(observations, "Python execution output:\n")
    if python_payload:
        return f"Here is the execution output I observed:\n\n{python_payload}"

    dag_payload = _extract_latest_observation_payload(observations, "DAG Execution Trace:\n")
    if dag_payload:
        return f"Here is the DAG execution trace I observed:\n\n{dag_payload}"

    for observation in reversed(observations):
        if not observation.startswith("Skill Output ("):
            continue
        _, _, payload = observation.partition("):\n")
        cleaned = payload.strip()
        if cleaned:
            return cleaned

    return (
        "I could not generate a full natural-language synthesis on this turn, "
        "but I did execute the requested tools."
    )


def run_interactive_loop(cortex_instance: Optional[CortexGraphDB] = None):
    from skill_factory import ensure_skill_store, get_manifest_snapshot as get_skills_manifest_snapshot, run_skill as run_custom_skill, save_skill as save_custom_skill
    ensure_skill_store()
    print("=== A_BOT v3.0 (Decoupled Engine) ===")
    print("Type 'exit' to quit.\n")

    # --- PHASE 2 PATCH: Pipe Core DB Reference ---
    orchestrator = OrchestratorFacade(cortex=cortex_instance)
    print(f"[SYSTEM] Session context initialized: {orchestrator.session_id}\n")
    
    # --- PHASE 2 PATCH: Async Proactive UI Interrupt ---
    def _queue_monitor():
        try:
            from infrastructure.web_watcher import CLI_QUEUE
            while True:
                msg = CLI_QUEUE.get()
                # Erase current 'You: ' prompt, print message, and re-print prompt
                sys.stdout.write('\r\033[K') 
                print(f"\n[PROACTIVE SYSTEM INITIATION]\nBot: {msg}\n")
                sys.stdout.write("You: ")
                sys.stdout.flush()
        except ImportError:
            pass

    import threading
    ui_thread = threading.Thread(target=_queue_monitor, daemon=True, name="CLI_Proactive_Monitor")
    ui_thread.start()
    # ------------------------------------------------

    while True:
        # We no longer need to check CLI_QUEUE manually here
        user_msg = input("You: ").strip()
        orchestrator.dream_monitor.update_activity()
        if not user_msg:
            continue

        from presentation.nlp_parser import process_user_input
        user_msg, system_log = process_user_input(user_msg)
        if system_log:
            print(system_log)

        # --- VECTOR 2 PATCH: Async Forge Router ---
        if user_msg.startswith("__SPAWN_FORGE__|"):
            parts = user_msg.split("|", 1)
            if len(parts) == 2:
                task_desc = parts[1].strip()
                import threading
                from application.skill_forge import SkillForge
                
                # Spawn detached thread so the UI instantly unlocks
                def _run_forge():
                    SkillForge().forge_on_demand(task_desc)
                
                threading.Thread(target=_run_forge, daemon=True, name="JIT_Forge").start()
                
                print(f"Bot: 🛠️ Acknowledged, Commander. I am spinning up a background thread to forge the '{task_desc}' tool. I will notify you when it passes the Zero-Trust Sandbox.")
            continue
        # ------------------------------------------

        from application.intent_router import handle_system_command
        sys_cmd_result = handle_system_command(user_msg)
        
        if sys_cmd_result != "System command not recognized. Try: /ingest, /weights, /cortex, /skills, /game_off, /save_skill, /run_skill, /exit, status, help, exit.":
            if sys_cmd_result == "__EXIT__":
                print("Bot: Goodbye!")
                break
            elif sys_cmd_result == "__INGEST__":
                orchestrator.cortex.absorb_directory()
                print("Bot: Cortex ingest complete.\n")
                continue
            elif sys_cmd_result == "__SKILLS__":
                manifest = get_skills_manifest_snapshot()
                if manifest:
                    import json
                    print(f"Bot: Skills manifest:\n{json.dumps(manifest, ensure_ascii=False, indent=2)}\n")
                else:
                    print("Bot: Skills manifest is empty. Use /save_skill after a successful Python run.\n")
                continue
            elif sys_cmd_result == "__RUN_VIEW_SKILLS__":
                ok, stdout, stderr = run_custom_skill("view_skills", {})
                if ok:
                    print(f"Bot:\n{stdout}\n")
                else:
                    print(f"Bot: Error running view_skills: {stderr}\n")
                continue
            elif sys_cmd_result == "__SAVE_SKILL__":
                from presentation.nlp_parser import _parse_save_skill_command
                skill_name, description, parse_error = _parse_save_skill_command(user_msg)
                if parse_error:
                    print(f"Bot: {parse_error}\n")
                else:
                    ok, message = save_custom_skill(skill_name or "", description or "", "# Saved code")
                    print(f"Bot: {message}\n")
                continue
            elif sys_cmd_result == "__RUN_SKILL__":
                from presentation.nlp_parser import _parse_run_skill_command
                skill_name, skill_args, parse_error = _parse_run_skill_command(user_msg)
                if parse_error:
                    print(f"Bot: {parse_error}\n")
                    continue
                else:
                    if not skill_args:
                        skill_args = {}
                    skill_args["_session_id"] = orchestrator.session_id
                    resolved_skill = (skill_name or "").strip().lower()
                    skill_timeout = 300 if resolved_skill in {"workflow_runner", "research_agent"} else 10
                    print(f"\n[SYSTEM] Executing skill '{resolved_skill}'...")
                    output = run_custom_skill(skill_name or "", skill_args, timeout_seconds=skill_timeout, max_output_chars=15000)
                    print(f"Skill Output:\n{output}\n")
                    continue
            else:
                print(f"Bot: {sys_cmd_result}\n")
                continue

        from infrastructure.cognitive_lock import acquire_llm_lock, release_llm_lock, set_user_waiting
        set_user_waiting(True)
        acquire_llm_lock(priority="user")
        try:
            for event in orchestrator.process_turn(user_msg):
                event_type = event.get("type")
                if event_type == "system_log":
                    print(event.get("content", ""))
                elif event_type == "message":
                    print(f"Bot: {event.get('content', '')}\n")
                elif event_type == "step_start":
                    print(f"[SYSTEM] {event.get('name', '')}...")
                elif event_type == "step_input":
                    print(f"Executing:\n{event.get('input', '')}")
                elif event_type == "chat_start":
                    print("[SYSTEM] Routing prompt to local inference engine...")
                    print("Bot: ", end="", flush=True)
                elif event_type == "chat_chunk":
                    print(event.get("content", ""), end="", flush=True)
                elif event_type == "spawn_researcher":
                    print(f"[SYSTEM] Background researcher spawned for: {event.get('topic')}")
    
            print()
        finally:
            release_llm_lock()
            set_user_waiting(False)

        try:
            from infrastructure.cortex_watcher import DROPZONE_PATH
            import datetime
            transcript_path = DROPZONE_PATH / f"transcript_{int(datetime.datetime.now().timestamp())}.txt"
            transcript_path.write_text(f"User: {user_msg}\nAssistant: End of turn.\n", encoding="utf-8")
        except Exception as e:
            print(f"[WARNING] Failed to drop transcript into cortex_dropzone: {e}")

if __name__ == "__main__":
    run_interactive_loop()
