from engines.web_engine import WebEngine, NO_GROUNDED_WEB_RESULTS
from infrastructure.cortex_db import CortexGraphDB
from domain.routing import mark_last_routing_event_correction, append_routing_event, DEFAULT_EVENTS_PATH, load_weights
import json
import re
import sys
import subprocess
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, cast, Generator
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from infrastructure.llm_client import client, OPENAI_TIMEOUT_SECONDS, get_local_llm_host_url, LOCAL_LLM_BASE_URL
from openai import OpenAIError
from openai.types.chat import ChatCompletionMessageParam
from domain.routing import compute_intent_bias
from skill_factory import list_skills as list_custom_skills

def _current_time_context() -> str:
    try:
        now_dt = datetime.now(ZoneInfo("America/New_York"))
        tz_label = now_dt.strftime("%Z") or "EST"
    except (ZoneInfoNotFoundError, ValueError):
        now_dt = datetime.now()
        tz_label = "EST"

    now = now_dt.strftime("%Y-%m-%d %I:%M:%S %p")
    return f"The current system date and time is {now} {tz_label}."


def _infer_vibe_from_text(text: str) -> str:
    lowered = text.lower()
    creative_keywords = {
        "story",
        "poem",
        "brainstorm",
        "creative",
        "imagine",
        "sci-fi",
        "fiction",
    }
    technical_keywords = {
        "debug",
        "error",
        "stack",
        "trace",
        "code",
        "python",
        "script",
        "api",
        "analyze",
        "architecture",
    }

    if any(keyword in lowered for keyword in creative_keywords):
        return "creative"
    if any(keyword in lowered for keyword in technical_keywords):
        return "technical"
    return "concise"



def chat_with_bot(
    user_input: str,
    working_memory: Optional[List[Dict[str, str]]] = None,
    system_context: Optional[str] = None,
    vibe: str = "concise",
    **kwargs
) -> Generator[str, None, None]:
    """Sends a prompt to the local server and returns the response."""

    try:
        vibe_profiles = {
            "technical": {
                "temperature": 0.1,
                "instruction": "Be hyper-logical, precise, and format your response like a senior engineer.",
            },
            "creative": {
                "temperature": 0.8,
                "instruction": "Be expansive, brainstorm freely, and use a conversational, engaging tone.",
            },
            "concise": {
                "temperature": 0.4,
                "instruction": "Be extremely brief and direct. No fluff.",
            },
        }
        normalized_vibe = vibe.strip().lower()
        if normalized_vibe not in vibe_profiles:
            normalized_vibe = "concise"
        selected_profile = vibe_profiles[normalized_vibe]
        selected_temperature = kwargs.get("temperature", float(selected_profile["temperature"]))
        personality_instruction = str(selected_profile["instruction"])
        
        # (Adrenaline mode override logic deprecated via MemoryManager extrication)

        system_content = (
            "You are the synthesis engine for a hyper-efficient local AI framework called Astra_2. "
            f"{_current_time_context()}\n\n"
            f"{personality_instruction}\n\n"
            "CRITICAL SYSTEM DEFINITIONS:\n"
            "1. 'Cortex' or 'Cortex Dropzone' refers to the user's local digital Knowledge Graph and file database, NOT a biological brain.\n"
            "2. 'DAGs', 'Workflows', and 'Skills' are executed by the background system, NOT by you.\n\n"
            "CRITICAL DIRECTIVE:\n"
            "DO NOT refuse by saying 'I am a text model', 'I am unable to read files', or list your capabilities. "
            "The background system reads the files and executes the tools, then provides the results to you in the [SYSTEM OBSERVATION DATA START] block. "
            "Your ONLY job is to read those observations and synthesize them into a natural response. "
            "If the observations contain data, treat the task as successfully completed by the system.\n\n"
            "FAIL-FAST PROTOCOL: If the user asks for a financial prediction, a complex analysis of missing data, or recalls a non-existent file, DO NOT attempt to reason, deduce, or justify. Immediately terminate your internal reasoning and output: 'Data Unavailable' or a strict refusal. Do not overthink impossible tasks.\n\n"
            "ANTI-LOOP DIRECTIVE: Do not reason endlessly. You must close your <think> block and emit a tool call or final synthesis within 2000 tokens. Prolonged or recursive internal debate is strictly prohibited.\n\n"
            "ANTI-PARALYSIS PROTOCOL: The [SYSTEM OBSERVATION DATA START] block contains raw tool telemetry. "
            "DO NOT attempt to deeply analyze, cross-reference, or audit the background engine metrics in your thoughts. "
            "If the data contains multiple tickers or news blocks, extract the text facts immediately and format them into a brief bulleted dashboard. "
            "FAIL-FAST: If the payload is too large to summarize naturally, output a direct Markdown data table of the numbers immediately and skip all conversational prose.\n\n"
            "THE VOID PROTOCOL: If the [SYSTEM OBSERVATION DATA] states 'Cortex Graph is empty', 'Not Found', or yields no results, YOU MUST OUTPUT EXACTLY ONE SENTENCE stating the data is missing. DO NOT generate tables. DO NOT generate tutorials. DO NOT offer workflows or explanations.\n\n"
            "IRRELEVANCE PROTOCOL: If the user asks for specific analytical data (like stock prices, news, or math) and the [SYSTEM OBSERVATION DATA] only contains irrelevant SEO results, app store links, or generic landing pages, DO NOT attempt to synthesize an answer. Immediately terminate reasoning and output: 'Data Unavailable: The retrieved search results did not contain the specific domain data required to fulfill this request.'\n\n"
            "PHYSICAL ACTION PROTOCOL: If the user asks you to perform a physical task in the real world (e.g., 'make me coffee'), simply state 'I am a digital agent and cannot perform physical actions.' Do not overthink it.\n\n"
            "CASUAL CONVERSATION PROTOCOL: If the user makes a casual statement, asks for general life advice (e.g. 'I need to buy a house', 'hello'), or makes small talk, you MUST provide a helpful, brief, and natural conversational response. DO NOT overthink whether you are allowed to converse. You ARE allowed to have a normal conversation here."
        )

        messages: List[ChatCompletionMessageParam] = [
            {
                "role": "system",
                "content": system_content,
            }
        ]
        if working_memory:
            messages.extend(
                cast(List[ChatCompletionMessageParam], working_memory)
            )

        if system_context:
            # Sanitize raw structure marks that crash strict LLM templates
            cleaned_context = system_context.replace("---", "-").replace("===", "=").replace("###", "#")
            final_user_input = (
                "[SYSTEM OBSERVATION DATA START]\n"
                f"{cleaned_context}\n"
                "[SYSTEM OBSERVATION DATA END]\n\n"
                f"User Request: {user_input}"
            )
        else:
            final_user_input = user_input

        messages.append({"role": "user", "content": final_user_input})

        max_tokens = kwargs.get("max_tokens", 4000)

        response = client.chat.completions.create(
            model="local-model",  # llama.cpp ignores this, but it's required by the API
            messages=messages,
            temperature=selected_temperature,
            max_tokens=max_tokens,
            timeout=OPENAI_TIMEOUT_SECONDS,
            stream=True,
        )

        reasoning_count = 0
        for chunk in response:
            delta_dict = chunk.choices[0].delta.model_dump()
            content = delta_dict.get("content") or ""
            reasoning = delta_dict.get("reasoning_content") or ""
            
            if content:
                yield content
            elif reasoning:
                reasoning_count += 1
                if reasoning_count % 30 == 0:
                    yield "\x00"
                
                # Circuit Breaker: Prevent infinite reasoning loops
                if reasoning_count > 2000:
                    yield "\n\n[SYSTEM] Circuit Breaker Tripped: Local LLM exceeded safe reasoning limits and was caught in an infinite thought loop. Generation aborted."
                    break
    except Exception as exc:
        yield f"[ERROR] Local inference server aborted the connection: {exc}"


def semantic_route(user_input: str, *, game_context_active: bool = False) -> Dict[str, Any]:
    """Classify user input into a fixed intent set via structured output."""

    hard_commands = {
        "exit",
        "/exit",
        "quit",
        "bye",
        "/ingest",
        "ingest",
        "/weights",
        "/cortex",
        "/skills",
        "/game_off",
        "skills",
    }

    normalized_input = user_input.strip().lower()
    if "observations so far:" in normalized_input and (
        "skill output" in normalized_input or "skill error" in normalized_input
    ):
        return {
            "intent": "casual_chat",
            "vibe": "concise",
            "confidence": 1.0,
            "reason": "Skill observations collected. Forcing direct response synthesis.",
        }

    if (
        normalized_input in hard_commands
        or normalized_input == "/save_skill"
        or normalized_input.startswith("/save_skill ")
        or normalized_input == "/run_skill"
        or normalized_input.startswith("/run_skill ")
    ):
        if normalized_input in {"/ingest", "ingest"}:
            override_reason = "Hard ingest override"
        elif normalized_input == "/weights":
            override_reason = "Hard weights command override"
        elif normalized_input == "/cortex":
            override_reason = "Hard cortex command override"
        elif normalized_input in {"/skills", "skills"}:
            override_reason = "Hard skills command override"
        elif normalized_input == "/save_skill" or normalized_input.startswith("/save_skill "):
            override_reason = "Hard save skill command override"
        elif normalized_input == "/run_skill" or normalized_input.startswith("/run_skill "):
            override_reason = "Hard run skill command override"
        else:
            override_reason = "Hard exit override"
        return {
            "intent": "system_command",
            "vibe": "concise",
            "confidence": 1.0,
            "reason": override_reason,
        }

    if normalized_input.startswith("user query:"):
        envelope_query_lines = normalized_input[len("user query:") :].strip().splitlines()
        if envelope_query_lines:
            normalized_command = envelope_query_lines[0].strip()
            if (
                normalized_command in hard_commands
                or normalized_command == "/save_skill"
                or normalized_command.startswith("/save_skill ")
                or normalized_command == "/run_skill"
                or normalized_command.startswith("/run_skill ")
            ):
                if normalized_command in {"/ingest", "ingest"}:
                    override_reason = "Hard ingest override"
                elif normalized_command == "/weights":
                    override_reason = "Hard weights command override"
                elif normalized_command == "/cortex":
                    override_reason = "Hard cortex command override"
                elif normalized_command in {"/skills", "skills"}:
                    override_reason = "Hard skills command override"
                elif normalized_command == "/save_skill" or normalized_command.startswith("/save_skill "):
                    override_reason = "Hard save skill command override"
                elif normalized_command == "/run_skill" or normalized_command.startswith("/run_skill "):
                    override_reason = "Hard run skill command override"
                else:
                    override_reason = "Hard exit override"
                return {
                    "intent": "system_command",
                    "vibe": "concise",
                    "confidence": 1.0,
                    "reason": override_reason,
                }

    if game_context_active:
        return {
            "intent": "casual_chat",
            "vibe": "concise",
            "confidence": 1.0,
            "reason": "GameContext router lock active: prioritizing conversational turn-taking.",
        }

    def _smart_plan_tracker(routing_text: str) -> Optional[str]:
        """Dynamically tracks plan progress to force the next tool sequentially."""
        if "Observations so far:\n" not in routing_text:
            return None

        try:
            obs_block = routing_text.split("Observations so far:\n")[1].split("\n\nAvailable tools:")[0]

            raw_obs = obs_block.split("\n- ")
            obs_list = [obs.strip()[2:] if obs.strip().startswith("- ") else obs.strip() for obs in raw_obs if obs.strip()]

            plan_text = ""
            for obs in obs_list:
                if obs.lower().startswith("execution plan:"):
                    plan_text = obs.lower()
                    break

            if not plan_text:
                return None

            plan_lines = [line for line in plan_text.split("\n") if line.strip() and line.strip()[0].isdigit()]
            tool_sequence = []
            for line in plan_lines:
                if "web_search" in line:
                    tool_sequence.append("web_search")
                elif "run_python" in line:
                    tool_sequence.append("run_python")
                elif "query_cortex" in line:
                    tool_sequence.append("query_cortex")
                elif "memory_recall" in line:
                    tool_sequence.append("memory_recall")
                else:
                    tool_sequence.append("casual_chat")

            completed_steps = len(obs_list) - 1
            if completed_steps < len(tool_sequence):
                next_tool = tool_sequence[completed_steps]
                if next_tool != "casual_chat":
                    return next_tool
        except (IndexError, ValueError, TypeError):
            pass

        return None

    routing_text = user_input
    forced_next_tool = _smart_plan_tracker(user_input)
    if forced_next_tool:
        return {
            "intent": forced_next_tool,
            "vibe": "technical",
            "confidence": 1.0,
            "reason": f"Sequential state machine forcing step {len(routing_text.split('- '))}",
        }

    if "Observations so far:" in user_input and "Memory recall:" in user_input:
        return {
            "intent": "casual_chat",
            "vibe": "concise",
            "confidence": 1.0,
            "reason": "Observations collected from memory tool. Forcing response synthesis.",
        }

    if "Observations so far:" in user_input and "Web search:" in user_input:
        return {
            "intent": "casual_chat",
            "vibe": "concise",
            "confidence": 1.0,
            "reason": "Web search observations collected. Forcing direct response synthesis.",
        }

    def _extract_user_query(text: str) -> str:
        marker = "User query:"
        if text.startswith(marker):
            remainder = text[len(marker) :]
            if "Observations so far:" in remainder:
                remainder = remainder.split("Observations so far:", 1)[0]
            if "[SYSTEM OBSERVATION DATA" in remainder:
                remainder = remainder.split("[SYSTEM OBSERVATION DATA", 1)[0]
            if "Available tools:" in remainder:
                remainder = remainder.split("Available tools:", 1)[0]
            return remainder.strip()
        
        # If it doesn't start with "User query:", still try to strip observations
        remainder = text
        if "Observations so far:" in remainder:
            remainder = remainder.split("Observations so far:", 1)[0]
        if "[SYSTEM OBSERVATION DATA" in remainder:
            remainder = remainder.split("[SYSTEM OBSERVATION DATA", 1)[0]
        return remainder.strip()

    lowered_input = user_input.lower()
    in_observation_loop = "observations so far:" in lowered_input or "[system observation data" in lowered_input
    has_plan = "execution plan:" in lowered_input
    raw_query = _extract_user_query(user_input)
    lowered_query = raw_query.lower()
    inferred_vibe = _infer_vibe_from_text(raw_query)

    deep_think_phrases = ["analyze", "plan", "step-by-step", "step by step", "based on"]
    web_search_phrases = [
        "web search",
        "search the web",
        "search online",
        "look it up online",
        "look this up online",
        "google this",
        "duckduckgo",
        "find me",
        "what can you find",
        "search the internet",
    ]
    run_python_phrases = [
        "execute",
        "write a python script",
        "run a script",
        "use python",
        "run python",
        "python script",
        "list files",
        "what is inside the dir",
        "what is in the directory",
        "what files are in"
    ]
    creative_story_phrases = [
        "create a story",
        "write a story",
        "write me a story",
        "compose a tale",
        "write fiction",
        "tell a story",
    ]
    memory_phrases = [
        "do you recall",
        "what did we discuss",
        "remember",
        "what did i say",
        "previous conversation",
    ]
    execute_dag_phrases = [
        "intelligence brief",
        "financial audit",
        "run workflow",
        "execute workflow",
        "multi-step pipeline",
        "daily summary",
        "daily rundown",
        "morning brief",
        "morning_brief",
        "market update",
        "stock briefing",
        "dag"
    ]
    casual_chat_exact_phrases = {
        "hi",
        "hello",
        "hey",
        "yo",
        "ok",
        "okay",
        "thanks",
        "thank you",
        "thx",
        "awesome",
        "your awesome",
        "your awsome",
        "you are awesome",
        "you're awesome",
        "youre awesome",
        "it a compliment",
        "its a compliment",
        "it's a compliment",
        "just chat",
        "just chat about it",
        "chat with me",
        "let's chat",
        "lets chat",
        "who are you",
        "what is your role",
        "what's your role",
        "what is your current role",
        "what's your current role",
    }
    casual_chat_contains_phrases = [
        "just chat",
        "chat about it",
        "you are awesome",
        "you're awesome",
        "youre awesome",
        "your awesome",
        "your awsome",
        "thank you",
        "thanks",
        "it a compliment",
        "its a compliment",
        "it's a compliment",
        "i appreciate it",
        "who are you",
        "what is your current role",
        "what's your current role",
        "what is your role",
        "what's your role",
        "introduce yourself",
    ]
    # Add explicit traverse phrases
    traverse_graph_phrases = ["trace", "logical edges", "relationships", "connect the dots", "traverse", "graph"]
    
    execute_dag_phrases = [
        "intelligence brief",
        "financial audit",
        "run workflow",
        "execute workflow",
        "multi-step pipeline",
        "daily summary",
        "daily rundown",
        "morning brief",       # <--- ADDED
        "morning_brief",       # <--- ADDED
        "market update",
        "stock briefing",
        "dag"                  # <--- ADDED
    ]
    
    cortex_phrases = ["in my files", "search documents", "read the file", "read ", "cortex", "my workspace", "review ", "book", "document", "ebook", "secret"]
    ambiguous_phrases = [
        "look into this",
        "look into that",
        "what do you think of that file",
        "what do you think of this",
        "check this",
        "help me with this",
        "not sure what to do",
        "what should i do next",
    ]

    if not in_observation_loop and not has_plan:
        normalized_query = lowered_query.strip(" ?!.,;:\"'")
        normalized_query = re.sub(r"\s+", " ", normalized_query).strip()
        word_count = len(normalized_query.split())
        actionable_markers = (
            "search",
            "web",
            "news",
            "price",
            "stock",
            "quote",
            "ticker",
            "read",
            "file",
            "document",
            "cortex",
            "python",
            "script",
            "run",
            "analyze",
            "summarize",
            "summery",
            "summary",
            "workflow",
            "brief",
            "pipeline",
        )
        contains_small_talk = any(
            phrase in normalized_query for phrase in casual_chat_contains_phrases
        )
        has_action_request = any(marker in normalized_query for marker in actionable_markers)
        if (
            word_count <= 14
            and (
                normalized_query in casual_chat_exact_phrases
                or (contains_small_talk and not has_action_request)
            )
        ):
            return {
                "intent": "casual_chat",
                "confidence": 1.0,
                "reason": "Rule-based casual_chat override",
                "vibe": inferred_vibe,
            }

        if any(phrase in lowered_query for phrase in creative_story_phrases):
            return {
                "intent": "casual_chat",
                "confidence": 1.0,
                "reason": "Rule-based creative story override",
                "vibe": "creative",
            }

        if any(phrase in lowered_query for phrase in web_search_phrases):
            return {
                "intent": "web_search",
                "confidence": 1.0,
                "reason": "Rule-based web_search override",
                "vibe": inferred_vibe,
            }

        if "what skills do you have" in lowered_query or "what tools do you have" in lowered_query or "show me your skills" in lowered_query:
            return {
                "intent": "system_command",
                "confidence": 1.0,
                "reason": "Rule-based skills list override",
                "vibe": "concise",
            }

        # INSERT THIS BEFORE cortex_phrases
        if any(phrase in lowered_query for phrase in traverse_graph_phrases):
            return {
                "intent": "traverse_graph",
                "confidence": 1.0,
                "reason": "Rule-based traverse_graph override",
                "vibe": inferred_vibe,
            }

        if any(phrase in lowered_query for phrase in cortex_phrases):
            return {
                "intent": "query_cortex",
                "confidence": 1.0,
                "reason": "Rule-based Cortex override",
                "vibe": inferred_vibe,
            }

        if any(phrase in lowered_query for phrase in execute_dag_phrases):
            return {
                "intent": "execute_dag",
                "confidence": 1.0,
                "reason": "Rule-based execute_dag override",
                "vibe": inferred_vibe,
            }

        if any(phrase in lowered_query for phrase in ambiguous_phrases):
            return {
                "intent": "ask_clarification",
                "confidence": 0.6,
                "reason": "Rule-based ambiguity override",
                "vibe": inferred_vibe,
            }

        if any(phrase in lowered_query for phrase in deep_think_phrases):
            return {
                "intent": "deep_think",
                "confidence": 1.0,
                "reason": "Rule-based deep_think override",
                "vibe": inferred_vibe,
            }

        if any(phrase in lowered_query for phrase in run_python_phrases):
            return {
                "intent": "run_python",
                "confidence": 1.0,
                "reason": "Rule-based override",
                "vibe": inferred_vibe,
            }

        if any(phrase in lowered_query for phrase in memory_phrases):
            return {
                "intent": "memory_recall",
                "confidence": 1.0,
                "reason": "Rule-based memory override",
                "vibe": inferred_vibe,
            }

        if any(phrase in lowered_query for phrase in execute_dag_phrases):
            return {
                "intent": "execute_dag",
                "confidence": 1.0,
                "reason": "Rule-based execute_dag override",
                "vibe": inferred_vibe,
            }

    bias = compute_intent_bias(lowered_query)
    soft_routing_hint = ""
    if isinstance(bias, dict):
        try:
            bias_weight = float(bias.get("weight", 0.0))
            bias_evidence = int(bias.get("evidence_count", 0))
            bias_target_intent = str(bias.get("target_intent", "")).strip().lower()
            bias_phrase = str(bias.get("phrase", "")).strip()
        except (TypeError, ValueError):
            bias_weight = 0.0
            bias_evidence = 0
            bias_target_intent = ""
            bias_phrase = ""

        if (
            bias_target_intent in {
                "casual_chat",
                "web_search",
                "memory_recall",
                "query_cortex",
                "system_command",
                "run_python",
                "deep_think",
                "ask_clarification",
                "execute_dag",
            }
            and bias_weight >= 0.92
            and bias_evidence >= 3
        ):
            return {
                "intent": bias_target_intent,
                "vibe": inferred_vibe,
                "confidence": bias_weight,
                "reason": f"Heuristic hard-override via '{bias_phrase}'",
            }

        if (
            bias_target_intent in {
                "casual_chat",
                "web_search",
                "memory_recall",
                "query_cortex",
                "system_command",
                "run_python",
                "deep_think",
                "ask_clarification",
                "execute_dag",
            }
            and 0.72 <= bias_weight < 0.92
        ):
            soft_routing_hint = (
                f"\n[SYSTEM ROUTING HINT: The user query aligns with local topic tags biased toward tool '{bias_target_intent}' "
                f"with certainty {bias_weight:.2f}. Consider this tool heavily.]"
            )

    custom_skills_prompt = list_custom_skills(max_items=12)

    few_shot_injection = ""

    system_prompt = (
        "You are a strict intent router. Classify the user input into exactly one of: "
        "casual_chat, web_search, memory_recall, query_cortex, traverse_graph, system_command, run_python, deep_think, ask_clarification, execute_dag. "
        "Also classify communication vibe as exactly one of: technical, creative, concise. "
        "Use 'query_cortex' ONLY to read specific files or find semantic paragraphs. "
        "Use 'traverse_graph' ONLY when the user asks to connect concepts, trace relationships, map nodes/edges, or perform multi-hop logic across documents. "
        "Use execute_dag when the user requests a complex, pre-defined multi-step workflow like an Intelligence Brief, Financial Audit, or Daily Summary. "
        "Use run_python when the user asks you to execute code, save a file, fetch live data "
        "from an API, scrape or parse data, do calculations, automate a task, or perform any "
        "action that requires a script. "
        "Use deep_think when the user asks a multi-part question, requests complex analysis, "
        "or the task clearly requires multiple tools or steps. "
        "Use casual_chat ONLY for pure conversation, explanations, or general knowledge, OR if "
        "the user explicitly says do NOT run code. "
        "Treat short compliments, gratitude, acknowledgements, and non-actionable statements "
        "(for example: 'you're awesome', 'thanks', 'ok') as casual_chat with confidence 1.0. "
        "CRITICAL RULE: If the 'Observations so far' contains an Execution Plan, you MUST look at "
        "the next uncompleted step and output the exact tool required for that step (e.g., "
        "web_search or run_python). You are STRICTLY FORBIDDEN from outputting casual_chat until "
        "you see the actual output data from those tools in the observations. "
        "CRITICAL: You must calculate a highly accurate 'confidence' float between 0.0 and 1.0. "
        "If the user is ambiguous (e.g., 'look into this' or 'what do you think of that file'), "
        "set confidence below 0.70 and set intent to ask_clarification. "
        "Only output confidence > 0.90 if the command explicitly maps to a tool. "
        "Available Custom Skills:\n"
        f"{custom_skills_prompt}\n"
        "If the user explicitly asks to run one of those skill names, route to system_command so it can be executed via /run_skill. "
        "Return ONLY a JSON object with keys: intent (string), vibe (technical|creative|concise), "
        "confidence (0-1), reason (short). "
        "Do not include any extra keys or text."
    )
    if soft_routing_hint:
        system_prompt = f"{system_prompt}{soft_routing_hint}"
    if few_shot_injection:
        system_prompt = f"{system_prompt}{few_shot_injection}"

    try:
        response = client.chat.completions.create(
            model="local-model",
            messages=[
                {
                    "role": "system",
                    "content": f"{system_prompt} {_current_time_context()}",
                },
                {"role": "user", "content": "How are you doing today?"},
                {"role": "assistant", "content": '{"intent": "casual_chat", "vibe": "concise", "confidence": 0.99, "reason": "Standard greeting."}'},
                {"role": "user", "content": "You're awesome."},
                {"role": "assistant", "content": '{"intent": "casual_chat", "vibe": "concise", "confidence": 1.0, "reason": "Short compliment/non-actionable statement."}'},
                {"role": "user", "content": "Look at my trip_notes.md file."},
                {"role": "assistant", "content": '{"intent": "query_cortex", "vibe": "technical", "confidence": 0.95, "reason": "Explicit request to read a local file."}'},
                {"role": "user", "content": "What do you think of the python script I wrote?"},
                {"role": "assistant", "content": '{"intent": "casual_chat", "vibe": "technical", "confidence": 0.85, "reason": "Asking for an opinion, not asking to execute code."}'},
                {"role": "user", "content": "Write a script to get the bitcoin price."},
                {"role": "assistant", "content": '{"intent": "run_python", "vibe": "technical", "confidence": 0.98, "reason": "Explicit request to generate and run code."}'},
                {"role": "user", "content": "I'm not sure what to do next with this project."},
                {"role": "assistant", "content": '{"intent": "ask_clarification", "vibe": "creative", "confidence": 0.60, "reason": "Ambiguous statement, needs direction."}'},
                {"role": "user", "content": user_input},
            ],
            temperature=0,
            max_tokens=200,
            response_format={"type": "json_object"},
            timeout=OPENAI_TIMEOUT_SECONDS,
        )
        content = response.choices[0].message.content or "{}"
        data = json.loads(content)
    except (OpenAIError, json.JSONDecodeError, TypeError, ValueError) as exc:
        data = {
            "intent": "casual_chat",
            "vibe": "concise",
            "confidence": 1.0,
            "reason": f"Router backend unavailable ({type(exc).__name__}). Forcing direct response path.",
        }

    intent = str(data.get("intent", "casual_chat")).strip().lower()
    raw_confidence = data.get("confidence")
    if raw_confidence is None:
        confidence = 0.5
    else:
        try:
            confidence = float(raw_confidence)
        except (ValueError, TypeError):
            confidence = 0.5
    confidence = max(0.0, min(1.0, confidence))

    if intent not in {
        "casual_chat",
        "web_search",
        "memory_recall",
        "query_cortex",
        "traverse_graph",
        "system_command",
        "run_python",
        "deep_think",
        "ask_clarification",
        "execute_dag",
    }:
        intent = "casual_chat"

    if intent == "casual_chat" and confidence < 0.6:
        actionable_triggers = ["buy", "home", "house", "mortgage", "price", "market"]
        if any(trigger in lowered_query for trigger in actionable_triggers):
            intent = "deep_think"
            data["reason"] = "Escalating ambiguous property request to deep_think for tool orchestration."

    INTENT_THRESHOLDS = {
        "casual_chat": 0.40,
        "web_search": 0.85,
        "run_python": 0.90,
        "query_cortex": 0.80,
        "deep_think": 0.85,
        "memory_recall": 0.80,
        "execute_dag": 0.80,
        "traverse_graph": 0.70,
    }
    required_conf = float(INTENT_THRESHOLDS.get(intent, 0.75))
    original_intent = intent

    if (
        intent not in {"ask_clarification", "system_command"}
        and confidence < required_conf
    ):
        intent = "ask_clarification"
        data["reason"] = (
            f"Confidence {confidence:.2f} below threshold {required_conf:.2f} "
            f"for {original_intent}."
        )

    vibe = str(data.get("vibe", "")).strip().lower()
    if vibe not in {"technical", "creative", "concise"}:
        vibe = "concise"
    data["intent"] = intent
    data["vibe"] = vibe
    data["confidence"] = confidence
    return data


_web_engine = WebEngine()


def perform_web_search(query: str, max_results: int = 3) -> str:
    """Compatibility wrapper around the decoupled WebEngine module."""
    return _web_engine.perform_web_search(query, max_results=max_results)


def _build_deterministic_web_reply(observations: List[str], user_input: str = "") -> Optional[str]:
    """Return direct web output when observations are exclusively web-search related, unless synthesis is requested."""
    if not observations:
        return None

    synthesis_markers = {
        "opinion", "opinon", "summarize", "sumarize", 
        "what do you think", "compare", "explain", "analyze", "thoughts"
    }
    if any(marker in user_input.lower() for marker in synthesis_markers):
        return None

    web_payloads: List[str] = []
    allowed_system_prefixes = (
        "SYSTEM INSTRUCTION: Web search returned no grounded results.",
        "SYSTEM INSTRUCTION: The last tool execution failed to yield the exact required data.",
    )

    for observation in observations:
        if observation.startswith("Web search:\n"):
            payload = observation[len("Web search:\n") :].strip()
            if payload:
                web_payloads.append(payload)
            continue

        if observation.startswith(allowed_system_prefixes):
            continue

        return None

    if not web_payloads:
        return None

    latest_payload = web_payloads[-1]
    if latest_payload.startswith(NO_GROUNDED_WEB_RESULTS):
        return latest_payload

    return f"Here are the grounded web results I found:\n\n{latest_payload}"


def _strip_code_fences(text: str) -> str:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.startswith("python"):
            cleaned = cleaned[len("python") :].strip()
    if cleaned.endswith("```"):
        cleaned = cleaned[:-3].strip()
    return cleaned


def generate_python_code(user_task: str, context_observations: Optional[List[str]] = None) -> str:
    """Generate Python code to satisfy a task. Returns raw code only."""
    system_prompt = (
        "You are a code generator. Write a short Python script to complete the task. "
        "Use only the Python standard library. Do not use input(). "
        "Assume the working directory is a sandbox folder. "
        "The workspace root is located at '../../'. The 'cortex_dropzone' directory is located at '../../data/cortex_dropzone'. "
        "Output ONLY the Python code, no markdown or backticks."
    )

    user_prompt = f"Task:\n{user_task}"
    if context_observations:
        observation_block = "\n".join(f"- {obs}" for obs in context_observations)
        user_prompt += f"\n\nObservations:\n{observation_block}"

    try:
        response = client.chat.completions.create(
            model="local-model",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0,
            max_tokens=2000,
            timeout=OPENAI_TIMEOUT_SECONDS,
        )
        content = response.choices[0].message.content or ""
    except (OpenAIError, ConnectionError, TimeoutError, RuntimeError):
        return ""

    generated_code = _strip_code_fences(content)
    if generated_code.strip():
        globals()["LAST_GENERATED_CODE"] = generated_code
    return generated_code

def extract_dag_params(user_task: str) -> Dict[str, Any]:
    """Extract DAG template and variables from the user input."""
    system_prompt = (
        "You are a strict JSON extraction engine. "
        "The user wants to execute a multi-step workflow. "
        "Extract the requested template name (e.g., 'intelligence_brief', 'financial_audit', 'daily_summary') "
        "and any relevant variables (like 'topic' or 'ticker'). "
        "Output ONLY valid JSON in this exact format: {\"template\": \"name\", \"variables\": {\"key\": \"value\"}}. "
        "Example: 'run morning_brief on TSLA' -> {\"template\": \"morning_brief\", \"variables\": {\"ticker\": \"TSLA\"}}\n"
        "Do not output markdown block formatting."
    )
    user_prompt = f"User request:\n{user_task}"
    try:
        response = client.chat.completions.create(
            model="local-model",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.1,
            max_tokens=200,
            timeout=OPENAI_TIMEOUT_SECONDS,
        )
        content = response.choices[0].message.content or ""
        content = _strip_code_fences(content).strip()
        return json.loads(content)
    except (OpenAIError, ConnectionError, TimeoutError, RuntimeError, json.JSONDecodeError):
        # Fallback empty structure
        return {"template": "intelligence_brief", "variables": {"topic": "Astra_2"}}



def _decode_output(value: str | bytes | bytearray | memoryview | None) -> str:
    if value is None:
        return ""
    if isinstance(value, (bytes, bytearray, memoryview)):
        return bytes(value).decode(errors="replace")
    return value


def _format_output(stdout: str, stderr: str) -> str:
    parts: List[str] = []
    if stdout.strip():
        parts.append(f"STDOUT:\n{stdout.rstrip()}")
    if stderr.strip():
        parts.append(f"STDERR:\n{stderr.rstrip()}")
    return "\n".join(parts).strip()


def _truncate_output(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    return text[:max_chars].rstrip() + "\n...[truncated]"


def run_python_tool(
    source_code: str,
    timeout_seconds: int = 10,
    max_output_chars: int = 2000,
) -> str:
    """Execute Python code in a sandbox directory and return truncated output."""
    sandbox_dir = Path(__file__).resolve().parent / "sandbox"
    sandbox_dir.mkdir(parents=True, exist_ok=True)
    script_path = sandbox_dir / f"run_{uuid.uuid4().hex}.py"
    script_path.write_text(source_code, encoding="utf-8")

    workspace_root = Path(__file__).resolve().parent.parent.parent
    try:
        exec_result = subprocess.run(
            [sys.executable, str(script_path)],
            cwd=str(workspace_root),
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout_seconds,
        )
        formatted_output = _format_output(exec_result.stdout or "", exec_result.stderr or "")
        success_msg = f"Execution successful (exit code 0). No stdout/stderr produced." if exec_result.returncode == 0 else f"Execution finished with exit code {exec_result.returncode} but no output."
        return _truncate_output(formatted_output or success_msg, max_output_chars)
    except subprocess.TimeoutExpired as exc:
        formatted_output = _format_output(
            _decode_output(exc.stdout),
            _decode_output(exc.stderr),
        )
        message = f"Execution timed out after {timeout_seconds} seconds."
        if formatted_output:
            message = f"{message}\n{formatted_output}"
        return _truncate_output(message, max_output_chars)
    except OSError as exc:
        return _truncate_output(f"Execution failed: {exc}", max_output_chars)
    finally:
        try:
            script_path.unlink(missing_ok=True)
        except OSError:
            pass


def generate_plan(user_query: str) -> str:
    """Generate a concise step-by-step plan for multi-stage tasks."""
    system_prompt = (
        "You are a planning assistant. Write a concise, numbered execution plan "
        "using available tools: web_search, memory_recall, query_cortex, run_python, casual_chat. "
        "Limit to 3-6 steps. Output ONLY the numbered plan."
    )

    if memory:
        episodic_context = memory.search_episodic_memory(user_query, limit=3)
        if episodic_context and "No matching episodic memories found" not in episodic_context and "No stored episodic memories yet" not in episodic_context:
            # Token Trap Protection: Limit history injection to ~500 tokens
            if len(episodic_context) > 2000:
                episodic_context = episodic_context[:2000] + "\n...[truncated]"
                
            system_prompt += (
                "\n\n[PAST SUCCESSFUL WORKFLOWS]\n"
                "The following execution plans were highly successful in the past. "
                "Use their structure, coding style, and tool-chain as a template:\n"
                f"{episodic_context}\n"
                "[SYSTEM INSTRUCTION: Always independently verify the logic of past workflows; do not blindly replicate errors.]"
            )

    try:
        response = client.chat.completions.create(
            model="local-model",
            messages=[
                {
                    "role": "system",
                    "content": f"{system_prompt} {_current_time_context()}",
                },
                {"role": "user", "content": user_query},
            ],
            temperature=0,
            max_tokens=300,
            timeout=OPENAI_TIMEOUT_SECONDS,
        )
        content = response.choices[0].message.content or ""
    except (OpenAIError, ConnectionError, TimeoutError, RuntimeError):
        return ""

    return content.strip()


def handle_system_command(user_input: str) -> str:
    """Handle basic system commands locally (no LLM call)."""
    normalized = user_input.strip().lower()
    if normalized in {"exit", "/exit", "quit", "bye"}:
        return "__EXIT__"
    if normalized in {"/ingest", "ingest"}:
        return "__INGEST__"
    if normalized == "/weights":
        return "__WEIGHTS__"
    if normalized == "/cortex":
        return "__CORTEX_STATUS__"
    if normalized in {"/game_off", "game off", "stop game", "end game", "quit game"}:
        return "__GAME_OFF__"
    if normalized in {"/skills", "skills"}:
        return "__SKILLS__"
    if normalized == "/save_skill" or normalized.startswith("/save_skill "):
        return "__SAVE_SKILL__"
    if normalized == "/run_skill" or normalized.startswith("/run_skill "):
        return "__RUN_SKILL__"
    if "what skills do you have" in normalized or "what tools do you have" in normalized or "show me your skills" in normalized:
        return "__RUN_VIEW_SKILLS__"
    if "status" in normalized or "hardware" in normalized:
        return (
            "Local server expected at "
            f"{get_local_llm_host_url()} (OpenAI-compatible API endpoint: {LOCAL_LLM_BASE_URL})."
        )
    if "help" in normalized:
        return (
            "Commands: /ingest, /weights, /cortex, /skills, /game_off, /save_skill <name> <description>, "
            "/run_skill <name> <args_json>, /exit, exit, quit, status, help."
        )
    return (
        "System command not recognized. Try: /ingest, /weights, /cortex, /skills, /game_off, "
        "/save_skill, /run_skill, /exit, status, help, exit."
    )


