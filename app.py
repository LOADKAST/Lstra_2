import os
import sys
from pathlib import Path

# Ensure workspace root and src directory are in sys.path
WORKSPACE_ROOT = str(Path(__file__).parent.resolve())
SRC_PATH = os.path.join(WORKSPACE_ROOT, "src")
if SRC_PATH not in sys.path:
    sys.path.insert(0, SRC_PATH)
if WORKSPACE_ROOT not in sys.path:
    sys.path.insert(0, WORKSPACE_ROOT)

import chainlit as cl
import json
from presentation.nlp_parser import process_user_input
from application.intent_router import (
    semantic_route, 
    handle_system_command, 
    chat_with_bot,
    perform_web_search,
    generate_python_code,
    run_python_tool
)
from domain.memory import MemoryManager
from skill_factory import run_skill
from infrastructure.cortex_db import CortexGraphDB

from main import start_llm_server, stop_llm_server
start_llm_server()

# Initialize memory and cortex for the web session
memory = MemoryManager()
cortex = CortexGraphDB()

@cl.on_chat_start
async def start():
    await cl.Message(content="=== Astra_2 Web UI Initialized ===\n*Full Engine Parity Online.*").send()
    cl.user_session.set("memory", memory)

@cl.on_message
async def main(message: cl.Message):
    user_msg = message.content.strip()
    if not user_msg:
        return

    # 1. Pass through your NLP Interceptor
    rewritten_msg, system_log = process_user_input(user_msg, memory_manager=memory)
    
    if system_log:
        await cl.Message(content=f"*{system_log}*").send()

    # 2. Check for Skill Overrides (e.g., /run_skill)
    if rewritten_msg.startswith("/run_skill"):
        parts = rewritten_msg.split(" ", 2)
        skill_name = parts[1]
        args = json.loads(parts[2]) if len(parts) > 2 else {}
        
        output = run_skill(skill_name, args)
        await cl.Message(content=output).send()
        return

    # 3. Multi-Step Observation & Execution Loop
    observations = []
    max_iterations = 4
    previous_intent = None

    for step in range(1, max_iterations + 1):
        # Build routing input with accumulated observations
        observation_block = "\n".join(f"- {obs}" for obs in observations) if observations else ""
        routing_input = (
            f"User query:\n{rewritten_msg}\n\n"
            f"Observations so far:\n{observation_block}\n\n"
            "Available tools: web_search, query_cortex, run_python, system_command, casual_chat. "
            "Do you need more information, or are you ready to output casual_chat?"
        )
        
        if step == 1 and rewritten_msg.startswith("!search "):
            intent = "web_search"
            rewritten_msg = rewritten_msg[len("!search "):].strip()
        else:
            route = semantic_route(routing_input, game_context_active=False)
            intent = route["intent"]

        # Anti-Repetition Guard
        if intent == previous_intent and intent not in {"run_python", "casual_chat"}:
            intent = "casual_chat"
            observations.append("SYSTEM INSTRUCTION: Tool loop detected. Forcing synthesis.")
        previous_intent = intent
        
        if intent == "casual_chat":
            msg = cl.Message(content="")
            await msg.send()
            
            # Format observations for the system prompt
            system_context = "\n".join(observations) if observations else None
            
            stream = chat_with_bot(rewritten_msg, memory_manager=memory, system_context=system_context, vibe=route.get("vibe", "concise"))
            for chunk in stream:
                if chunk != "\x00":
                    await msg.stream_token(chunk)
            await msg.update()
            
            # Record to memory
            memory.add_message("user", rewritten_msg)
            memory.add_message("assistant", msg.content)
            break
            
        elif intent == "web_search":
            async with cl.Step(name="Web Search"):
                web_facts = perform_web_search(rewritten_msg, max_results=3)
                observations.append(f"Web search:\n{web_facts}")
                
        elif intent == "run_python":
            async with cl.Step(name="Python Sandbox") as step_ui:
                code = generate_python_code(rewritten_msg, observations)
                if code:
                    step_ui.input = code
                    output = run_python_tool(code)
                    step_ui.output = output
                    observations.append(f"Python execution output:\n{output}")
                else:
                    step_ui.output = "No code generated."
                    observations.append("Python execution failed: No code generated.")
                    
        elif intent == "query_cortex":
            async with cl.Step(name="Cortex DB"):
                cortex_data = cortex.query_cortex(rewritten_msg)
                observations.append(f"Cortex Retrieval:\n{cortex_data}")

        elif intent == "system_command":
            result = handle_system_command(rewritten_msg)
            await cl.Message(content=f"**System Command Output:**\n{result}").send()
            break
            
        else:
            async with cl.Step(name=f"Tool: {intent}"):
                observations.append(f"Tool {intent} executed (placeholder).")
