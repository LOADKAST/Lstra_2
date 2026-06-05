import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

import json
import os
import re
from typing import Any, Dict, List, Optional

from infrastructure.llm_client import client, OPENAI_TIMEOUT_SECONDS
from skill_factory import save_skill

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
HISTORY_PATH = WORKSPACE_ROOT / "data" / "sandbox_history.jsonl"

class SkillForge:
    """
    Tier 2: The Repetition Heuristic.
    Analyzes sandbox history to autonomously forge permanent skills.
    """
    
    def __init__(self, history_limit: int = 20):
        self.history_limit = history_limit
        
    def _read_history(self) -> List[Dict[str, Any]]:
        if not HISTORY_PATH.exists():
            return []
            
        entries = []
        try:
            with open(HISTORY_PATH, "r", encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        entries.append(json.loads(line))
        except Exception as e:
            print(f"[SKILL FORGE] Error reading history: {e}")
            
        return entries[-self.history_limit:]

    def run_forge_cycle(self) -> None:
        """Called by DreamMonitor to analyze logs and forge new skills."""
        print("[SKILL FORGE] Analyzing sandbox telemetry for repetitive patterns...")
        
        history = self._read_history()
        if len(history) < 3:
            print("[SKILL FORGE] Insufficient telemetry data. Sleeping.")
            return

        # Prepare the dataset for the LLM
        dataset = []
        for idx, entry in enumerate(history, 1):
            dataset.append(f"Task {idx}: {entry.get('task')}\nCode:\n{entry.get('code')}\n---")
            
        history_text = "\n".join(dataset)

        system_prompt = (
            "You are Astra's Autopoietic Skill Forge. Your job is to analyze temporary sandbox scripts "
            "and look for repetitive workflows. If a task type appears 3 or more times, abstract it into a generic, "
            "robust Python skill.\n\n"
            "CRITICAL CONSTRAINTS:\n"
            "1. Output ONLY a valid JSON object. No markdown formatting outside the JSON.\n"
            "2. The script MUST define a `def run(args: dict):` entry point.\n"
            "3. Use `args.get('key', default)` to prevent KeyErrors.\n\n"
            "JSON SCHEMA:\n"
            "{\n"
            "  \"pattern_found\": boolean,\n"
            "  \"reasoning\": \"string explaining the pattern\",\n"
            "  \"skill_name\": \"snake_case_name\",\n"
            "  \"description\": \"Short description\",\n"
            "  \"code\": \"def run(args: dict):\\n    ...\"\n"
            "}"
        )

        try:
            response = client.chat.completions.create(
                model="local-model",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": f"Sandbox History:\n{history_text}"}
                ],
                temperature=0.1,
                max_tokens=2500,
                response_format={"type": "json_object"},
                timeout=OPENAI_TIMEOUT_SECONDS,
            )
            
            content = response.choices[0].message.content or "{}"
            payload = json.loads(content)
            
            if not payload.get("pattern_found"):
                print("[SKILL FORGE] No actionable patterns detected. Sleeping.")
                return
                
            skill_name = payload.get("skill_name", "auto_forged_skill")
            description = payload.get("description", "Autonomously forged skill.")
            code = payload.get("code", "")
            
            if not code or not skill_name:
                return
                
            print(f"[SKILL FORGE] Pattern Detected! Forging new skill: '{skill_name}'...")
            print(f"[SKILL FORGE] Reasoning: {payload.get('reasoning')}")
            
            # Send it to the Zero-Trust Crucible
            success, msg = save_skill(skill_name, description, code)
            
            if success:
                print(f"[SKILL FORGE] SUCCESS: {msg}")
                # Clear the history so we don't forge the exact same skill tomorrow
                self._clear_history()
            else:
                print(f"[SKILL FORGE] FAILED DRY-RUN: {msg}")
                
        except Exception as e:
            print(f"[SKILL FORGE ERROR] Cycle failed: {e}")

    def forge_on_demand(self, task_description: str) -> None:
        """Tier 1: Explicit JIT Delegation. Forges a tool instantly based on user command."""
        from infrastructure.web_watcher import CLI_QUEUE
        
        system_prompt = (
            "You are Astra's Autopoietic Skill Forge. The user has explicitly requested a new permanent tool.\n"
            "Generate a robust Python script to solve the requested task.\n"
            "CRITICAL CONSTRAINTS:\n"
            "1. Output ONLY a valid JSON object. No markdown formatting outside the JSON.\n"
            "2. The script MUST define a `def run(args: dict):` entry point.\n"
            "3. Use `args.get('key', default)` to prevent KeyErrors.\n\n"
            "JSON SCHEMA:\n"
            "{\n"
            "  \"skill_name\": \"snake_case_name\",\n"
            "  \"description\": \"Short description\",\n"
            "  \"code\": \"def run(args: dict):\\n    ...\"\n"
            "}"
        )

        try:
            response = client.chat.completions.create(
                model="local-model",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": f"Task Description: {task_description}"}
                ],
                temperature=0.2, # Slightly higher than passive forge for creativity
                max_tokens=2500,
                response_format={"type": "json_object"},
                timeout=OPENAI_TIMEOUT_SECONDS,
            )
            
            content = response.choices[0].message.content or "{}"
            payload = json.loads(content)
            
            skill_name = payload.get("skill_name", "jit_forged_skill")
            description = payload.get("description", "Autonomously JIT forged skill.")
            code = payload.get("code", "")
            
            if not code or not skill_name:
                CLI_QUEUE.put(f"[SKILL FORGE] JIT Forge failed: LLM returned empty code.")
                return
                
            # Send it to the Zero-Trust Crucible
            success, msg = save_skill(skill_name, description, code)
            
            if success:
                CLI_QUEUE.put(f"🚀 JIT Forge Complete! New skill '{skill_name}' is now online and ready to use.\nDetails: {msg}")
            else:
                CLI_QUEUE.put(f"⚠️ JIT Forge Failed Dry-Run Validation for '{skill_name}':\n{msg}")
                
        except Exception as e:
            CLI_QUEUE.put(f"⚠️ JIT Forge Exception: {e}")

    def _clear_history(self) -> None:
        """Wipes the log after a successful forge to prevent infinite duplicates."""
        try:
            # We wipe it, or alternatively archive it.
            if HISTORY_PATH.exists():
                HISTORY_PATH.write_text("", encoding="utf-8")
        except OSError:
            pass

if __name__ == "__main__":
    # Allows manual stress-testing of the Forge
    forge = SkillForge()
    forge.run_forge_cycle()
    forge = SkillForge()
    forge.run_forge_cycle()
