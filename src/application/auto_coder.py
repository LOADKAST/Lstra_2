import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from infrastructure.llm_client import OpenAIError
from infrastructure.llm_client import client as shared_client
from skill_factory import (
    SKILLS_DIR,
    SKILL_LOCK,
    _execute_skill_code,
    _save_manifest,
    _validate_skill_code,
    get_manifest_snapshot,
)

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
DROPZONE_DIR = WORKSPACE_ROOT / "data" / "cortex_dropzone"

class NeuromodulationController:
    """State Machine mapping specific Python errors to LLM Temperature deltas."""
    def __init__(self, base_temp: float = 0.2):
        self.base_temp = base_temp
        self.current_temp = base_temp
        
        self.exploit_errors = ["SyntaxError", "IndentationError", "NameError", "KeyError", "IndexError", "ValueError", "TypeError", "ModuleNotFoundError"]
        self.explore_errors = ["AttributeError", "Exception", "EmptyRetrievalError"]

    def calculate_temp(self, error_trace: str) -> float:
        delta = 0.0
        trigger = "Unknown"
        
        if not error_trace or error_trace == "None":
            return self.base_temp

        for err in self.exploit_errors:
            if err in error_trace:
                delta = -0.1
                trigger = err
                break
                
        if delta == 0.0:
            for err in self.explore_errors:
                if err in error_trace:
                    delta = 0.4
                    trigger = err
                    break
                    
        # If no specific mapping, apply a default Adrenaline spike for general failures
        if delta == 0.0:
            delta = 0.3
            trigger = "GenericFailure"

        new_temp = max(0.01, min(1.0, self.base_temp + delta))
        print(f"[NEUROMODULATION] State Transition: [Pre: {self.base_temp:.2f}] -> [Trigger: {trigger}] -> [Delta: {delta:+.2f}] -> [New State: {new_temp:.2f}]")
        self.current_temp = new_temp
        return new_temp


class AutoCoder:
    """
    Background daemon that implements the Actor-Critic loop for Skill Auto-Correction.
    """

    def __init__(self) -> None:
        self._client = shared_client
        self.max_attempts = 3
        self.timeout_seconds = 10
        DROPZONE_DIR.mkdir(parents=True, exist_ok=True)

    def run_auto_correction_cycle(self) -> None:
        """Execute one complete triage and correction cycle for the most broken skill."""
        print("[AUTO CODER] Initiating Triage...")
        manifest = get_manifest_snapshot()

        # 1. The Triage
        broken_skills = []
        for skill_name, data in manifest.items():
            if data.get("failure_count", 0) > 0:
                broken_skills.append((skill_name, data))

        if not broken_skills:
            print("[AUTO CODER] No broken skills found. Sleeping.")
            return

        # Sort by failure_count descending
        broken_skills.sort(key=lambda x: x[1].get("failure_count", 0), reverse=True)

        target_skill_name, target_data = broken_skills[0]
        failure_count = target_data.get("failure_count", 0)
        last_error = target_data.get("last_error", "Unknown error")
        filename = target_data.get("filename", f"{target_skill_name}.py")

        skill_path = SKILLS_DIR / filename
        if not skill_path.exists():
            print(f"[AUTO CODER] Source file missing for {target_skill_name}")
            return

        print(
            f"[AUTO CODER] Triaged {target_skill_name} ({failure_count} failures). "
            "Initiating Actor-Critic Loop."
        )

        original_code = skill_path.read_text(encoding="utf-8")

        # --- PHASE 3 PATCH: Persistent Neuromodulation State ---
        controller = NeuromodulationController(base_temp=0.2)

        for attempt in range(1, self.max_attempts + 1):
            print(f"[AUTO CODER] Attempt {attempt}/{self.max_attempts} for {target_skill_name}...")

            # 2. The Actor
            fixed_code = self._prompt_actor(target_skill_name, original_code, last_error, attempt, controller)
            if not fixed_code:
                print("[AUTO CODER] LLM failed to generate code.")
                continue

            # Basic AST check before even running (The Static Critic)
            valid, issues = _validate_skill_code(fixed_code)
            if not valid:
                last_error = "Syntax/Security Error:\n" + "\n".join(issues)
                print(f"[AUTO CODER] Static AST Critic rejected code: {issues[0]}")
                continue

            # 3. The Critic (Option C: Execution Dry Run)
            print("[AUTO CODER] Executing Sandbox Dry Run...")
            
            # Automatically synthesize dummy JSON payload
            dummy_args = {"dummy_dry_run": True, "ticker": "AAPL", "query": "test"}

            returncode, stdout, stderr = _execute_skill_code(
                fixed_code,
                args=dummy_args,
                timeout_seconds=self.timeout_seconds,
            )

            if returncode == 0:
                print(f"[AUTO CODER] SUCCESS! Exit code 0 for {target_skill_name}.")
                

                try:
                    with SKILL_LOCK:
                        # Overwrite original atomically
                        temp_skill = skill_path.with_suffix(".tmp")
                        temp_skill.write_text(fixed_code, encoding="utf-8")
                        os.replace(temp_skill, skill_path)
    
                        # Update manifest
                        manifest = get_manifest_snapshot()  # Reload
                        if target_skill_name in manifest:
                            manifest[target_skill_name]["failure_count"] = 0
                            manifest[target_skill_name]["last_error"] = ""
                            import hashlib
    
                            manifest[target_skill_name]["hash"] = hashlib.sha256(
                                fixed_code.encode("utf-8")
                            ).hexdigest()
                            manifest[target_skill_name]["last_updated"] = (
                                datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
                            )
                            _save_manifest(manifest)
                    print(f"[AUTO CODER] Skill {target_skill_name} successfully auto-corrected and promoted.")
                except OSError as e:
                    print(f"[AUTO CODER] Critical IO Error during promotion: {e}")
                return
            else:
                last_error = f"Exit code: {returncode}\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}"
                short_err = stderr.splitlines()[-1] if stderr.strip() else stdout.splitlines()[-1] if stdout.strip() else f"Code {returncode}"
                print(f"[AUTO CODER] Critic rejected execution. Error: {short_err[:100]}")

        # 4. The Circuit Breaker trips
        print(f"[AUTO CODER] CIRCUIT BREAKER TRIPPED for {target_skill_name}.")
        quarantine_file = DROPZONE_DIR / f"QUARANTINE_{target_skill_name}.md"
        report = (
            f"# QUARANTINE REPORT: Skill Auto-Correction Failed\n"
            f"**Skill**: {target_skill_name}\n"
            f"**Max Attempts**: {self.max_attempts}\n\n"
            f"## Final Validation Error\n```text\n{last_error}\n```\n\n"
            f"## Original Code\n```python\n{original_code}\n```\n"
        )
        try:
            temp_quar = quarantine_file.with_suffix(".tmp")
            temp_quar.write_text(report, encoding="utf-8")
            os.replace(temp_quar, quarantine_file)
            print(f"[AUTO CODER] Dropped quarantine report for {target_skill_name}.")
        except OSError as e:
            print(f"[AUTO CODER] Failed to drop quarantine report: {e}")

    def _prompt_actor(self, skill_name: str, code: str, error: str, attempt: int, controller: NeuromodulationController) -> Optional[str]:
        prompt = (
            "You are a Staff-Level Python Engineer. "
            f"The custom skill '{skill_name}' has failed in production. "
            "Your task is to fix the bug based on the stack trace and return the full, corrected Python script.\n\n"
            "CRITICAL INSTRUCTIONS:\n"
            "1. Output ONLY the raw Python code enclosed in a ```python ... ``` block.\n"
            "2. Do not explain your changes. Just write the code.\n"
            "3. Ensure the script defines a top-level `run(args: dict)` function.\n"
            "4. Make it robust against missing dictionary keys using `.get()`.\n\n"
            f"### LAST ERROR / STACK TRACE:\n{error}\n\n"
            f"### ORIGINAL SOURCE CODE:\n```python\n{code}\n```"
        )
        
        # --- PHASE 3 PATCH: Utilize Stateful Temperature ---
        if attempt == 1:
            temp = controller.base_temp
        else:
            temp = controller.calculate_temp(error)

        try:
            response = self._client.chat.completions.create(
                model="local-model",
                messages=[{"role": "user", "content": prompt}],
                temperature=temp,
                max_tokens=2048,
            )
            content = response.choices[0].message.content or ""

            # Extract python block
            m = re.search(r"```python\s+(.*?)\s+```", content, re.DOTALL)
            if m:
                return m.group(1).strip()

            # Fallback if no code block tags
            if "def run" in content:
                return content.strip()

            return None
        except Exception as e:
            print(f"[AUTO CODER] Actor LLM Exception: {e}")
            return None
