import json
from typing import Any, Dict, Generator, Optional

from presentation.nlp_parser import process_user_input
from application.intent_router import (
    semantic_route, 
    handle_system_command, 
    chat_with_bot,
    perform_web_search,
    generate_python_code,
    run_python_tool
)
from skill_factory import run_skill
from infrastructure.cortex_db import CortexGraphDB
from infrastructure.cortex_watcher import CortexWatcher, DROPZONE_PATH
from application.dream_monitor import DreamMonitor
from skill_context import create_session
from pathlib import Path
from engines.web_engine import WebEngine

class OrchestratorFacade:
    def __init__(self, cortex: Optional[CortexGraphDB] = None):
        # --- PHASE 2 PATCH: Unified Graph Instance ---
        self.cortex = cortex if cortex is not None else CortexGraphDB()
        self.watcher = CortexWatcher(self.cortex)
        self.watcher.start()
        
        self.dream_monitor = DreamMonitor(ledger_path=Path("data/ledger.json"))
        self.dream_monitor.start()
        
        # --- PHASE 3 PATCH: Persistent Connection Pool ---
        self.web_engine = WebEngine()
        
        self.session_id = create_session()
        self.working_memory = []

    def process_turn(self, user_msg: str) -> Generator[Dict[str, Any], None, None]:
        """
        Executes a multi-step routing/tool loop for a single turn of conversation.
        Yields standard UI-agnostic events:
        - {"type": "system_log", "content": "..."}
        - {"type": "message", "content": "..."}
        - {"type": "step_start", "name": "..."}
        - {"type": "step_input", "input": "..."}
        - {"type": "step_end", "output": "..."}
        - {"type": "chat_start"}
        - {"type": "chat_chunk", "content": "..."}
        """
        user_msg = user_msg.strip()
        if not user_msg:
            return

        # 1. Pass through your NLP Interceptor
        rewritten_msg, system_log = process_user_input(user_msg)
        
        if system_log:
            yield {"type": "system_log", "content": system_log}

        if rewritten_msg.startswith("__SPAWN_RESEARCHER__|"):
            topic = rewritten_msg.split("|", 1)[1]
            yield {"type": "spawn_researcher", "topic": topic}
            return

        # 2. Check for Skill Overrides (e.g., /run_skill)
        if rewritten_msg.startswith("/run_skill"):
            parts = rewritten_msg.split(" ", 2)
            skill_name = parts[1]
            args = json.loads(parts[2]) if len(parts) > 2 else {}
            output = run_skill(skill_name, args)
            yield {"type": "message", "content": output}
            return



        from domain.schemas import get_astra_tools_schema, RunPythonArgs, QueryCortexArgs, WebSearchArgs, RunSkillArgs, TraverseGraphArgs
        from infrastructure.llm_client import client, OPENAI_TIMEOUT_SECONDS
        from pydantic import ValidationError
        import json
        import re
        from application.intent_router import generate_python_code
        from skill_factory import run_skill

        # Local mock import for python sandbox if not exposed
        def run_python_tool(code):
            from application.intent_router import run_python_tool as _rp
            return _rp(code)

        tools_schema = get_astra_tools_schema()
        
        # Initialize the orchestration conversation payload
        from application.intent_router import _current_time_context
        orchestration_messages = [
            {"role": "system", "content": f"You are Astra. You have access to local tools. Execute tools to gather data before answering.\nANTI-PARALYSIS PROTOCOL: If a tool returns 'Nodes found, but no relationships exist', 'Cortex Graph is empty', or fails to find the exact data, DO NOT call the tool again. Immediately respond to the user stating the data was not found.\n{_current_time_context()}"},
        ]
        
        orchestration_messages.extend(self.working_memory)
        orchestration_messages.append({"role": "user", "content": rewritten_msg})

        max_iterations = 5
        iteration_count = 0

        while iteration_count < max_iterations:
            iteration_count += 1
            
            try:
                response = client.chat.completions.create(
                    model="local-model",
                    messages=orchestration_messages,
                    tools=tools_schema,
                    tool_choice="auto",
                    temperature=0.2,
                    max_tokens=2000,
                    timeout=OPENAI_TIMEOUT_SECONDS,
                )
                
                response_msg = response.choices[0].message
                
                # Strip reasoning block from content if present
                def extract_and_strip_thoughts(text: str) -> str:
                    if not text: return text
                    clean_text = re.sub(r'<think>.*?</think>', '', text, flags=re.DOTALL | re.IGNORECASE)
                    if "<think>" in clean_text.lower():
                        clean_text = re.split(r'<think>', clean_text, flags=re.IGNORECASE)[0]
                    return clean_text.strip()

                if response_msg.content:
                    response_msg.content = extract_and_strip_thoughts(response_msg.content)
                
                orchestration_messages.append(response_msg.model_dump(exclude_none=True))

                if response.choices[0].finish_reason == "tool_calls":
                    for tool_call in response_msg.tool_calls:
                        tool_name = tool_call.function.name
                        
                        raw_args = tool_call.function.arguments
                        clean_args = extract_and_strip_thoughts(raw_args)
                        
                        tool_result = ""
                        # --- THE PYDANTIC GATEWAY ---
                        try:
                            if tool_name == "run_python":
                                validated_args = RunPythonArgs.model_validate_json(clean_args)
                                yield {"type": "step_start", "name": "Python Sandbox"}
                                yield {"type": "step_input", "input": validated_args.task_description}
                                recent_obs = [str(m.get("content", "")) for m in orchestration_messages if m.get("role") == "tool"][-3:]
                                code = generate_python_code(validated_args.task_description, recent_obs)
                                
                                if code:
                                    tool_result = run_python_tool(code)
                                    
                                    # --- ASTRA 4.0: SKILL FORGE TELEMETRY HOOK ---
                                    # Capture telemetry only if execution returned exit code 0
                                    if "exit code 0" in tool_result or "STDOUT:" in tool_result:
                                        try:
                                            history_file = Path("data/sandbox_history.jsonl")
                                            history_file.parent.mkdir(parents=True, exist_ok=True)
                                            
                                            log_entry = {
                                                "timestamp": int(__import__("time").time()),
                                                "task": validated_args.task_description.strip(),
                                                "code": code.strip()
                                            }
                                            
                                            with open(history_file, "a", encoding="utf-8") as f:
                                                f.write(json.dumps(log_entry, ensure_ascii=False) + "\n")
                                        except Exception:
                                            pass # Telemetry failures must never stall the orchestrator
                                    # ---------------------------------------------
                                else:
                                    tool_result = "Execution Error: No code generated."
                                    
                                yield {"type": "step_end", "output": tool_result}

                            elif tool_name == "query_cortex":
                                validated_args = QueryCortexArgs.model_validate_json(clean_args)
                                yield {"type": "step_start", "name": "Cortex DB"}
                                tool_result = self.cortex.query_cortex(validated_args.query)
                                yield {"type": "step_end", "output": tool_result}

                            elif tool_name == "web_search":
                                validated_args = WebSearchArgs.model_validate_json(clean_args)
                                yield {"type": "step_start", "name": "Web Search"}
                                # --- PHASE 3 PATCH: Reference Class Instance ---
                                tool_result = self.web_engine.perform_web_search(validated_args.query, validated_args.max_results)
                                yield {"type": "step_end", "output": tool_result}

                            elif tool_name == "run_skill":
                                validated_args = RunSkillArgs.model_validate_json(clean_args)
                                yield {"type": "step_start", "name": f"Skill: {validated_args.skill_name}"}
                                tool_result = run_skill(validated_args.skill_name, validated_args.args)
                                yield {"type": "step_end", "output": tool_result}
                                
                            elif tool_name == "traverse_graph":
                                validated_args = TraverseGraphArgs.model_validate_json(clean_args)
                                yield {"type": "step_start", "name": "Graph Traversal"}
                                tool_result = run_skill("traverse_graph", {"topic": validated_args.concept_a})
                                yield {"type": "step_end", "output": tool_result}

                            else:
                                tool_result = f"Execution Error: Unknown tool {tool_name}"

                        except ValidationError as e:
                            # Self-correction bounce
                            tool_result = f"Execution Error: Schema Validation Failed. Fix your JSON formatting: {e.json()}"
                            yield {"type": "system_log", "content": f"[PYDANTIC GATEWAY] Intercepted malformed args for {tool_name}. Bouncing back to LLM."}

                        orchestration_messages.append({
                            "role": "tool",
                            "tool_call_id": tool_call.id,
                            "name": tool_name,
                            "content": str(tool_result)[:4000] 
                        })
                        
                elif response.choices[0].finish_reason in ["stop", "length"]:
                    final_answer = response_msg.content or ""
                    yield {"type": "chat_start"}
                    yield {"type": "chat_chunk", "content": final_answer}
                    
                    self.working_memory.append({"role": "user", "content": rewritten_msg})
                    self.working_memory.append({"role": "assistant", "content": final_answer})
                    
                    if len(self.working_memory) > 10:
                        self.working_memory = self.working_memory[-10:]
                    break
                    
            except Exception as e:
                yield {"type": "system_log", "content": f"[ORCHESTRATOR ERROR] {e}"}
                break


