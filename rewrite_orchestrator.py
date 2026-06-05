import re

with open('src/application/orchestrator.py', 'r', encoding='utf-8') as f:
    content = f.read()

start_marker = "        observations = []"
end_marker = "                yield {\"type\": \"step_end\", \"output\": \"Done\"}\n"

start_idx = content.find(start_marker)
if start_idx == -1:
    print("Could not find start marker")
    exit(1)

end_idx = content.find(end_marker, start_idx)
if end_idx == -1:
    print("Could not find end marker")
    exit(1)

end_idx += len(end_marker)

new_loop = """        from domain.schemas import get_astra_tools_schema, RunPythonArgs, QueryCortexArgs, WebSearchArgs, RunSkillArgs, TraverseGraphArgs
        from infrastructure.llm_client import client, OPENAI_TIMEOUT_SECONDS
        from pydantic import ValidationError
        import json
        import re
        from application.intent_router import generate_python_code
        from engines.web_engine import perform_web_search
        from skill_factory import run_skill

        # Local mock import for python sandbox if not exposed
        def run_python_tool(code):
            from application.intent_router import run_python_tool as _rp
            return _rp(code)

        tools_schema = get_astra_tools_schema()
        
        # Initialize the orchestration conversation payload
        from application.intent_router import _current_time_context
        orchestration_messages = [
            {"role": "system", "content": f"You are Astra. You have access to local tools. Execute tools to gather data before answering.\\n{_current_time_context()}"},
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
                                code = generate_python_code(validated_args.task_description, [])
                                if code:
                                    tool_result = run_python_tool(code)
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
                                tool_result = perform_web_search(validated_args.query, validated_args.max_results)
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
"""

new_content = content[:start_idx] + new_loop + content[end_idx:]

with open('src/application/orchestrator.py', 'w', encoding='utf-8') as f:
    f.write(new_content)

print("Rewrote process_turn in orchestrator.py!")
