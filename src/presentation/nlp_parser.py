import re
import json
import difflib
from typing import Optional, Tuple, Dict, Any, cast


from routing_weights import CORRECTION_COMMAND_TO_INTENT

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


def process_user_input(user_input: str) -> Tuple[str, Optional[str]]:
    """
    CLEANED NLP PARSER: Only intercepts strict commands.
    Removes aggressive stock ticker and domain regex overrides.
    """
    clean_input = user_input.strip()
    
    # 1. Strict Background Daemon Trigger
    if clean_input.startswith("!research "):
        topic = clean_input[len("!research "):].strip()
        return f"__SPAWN_RESEARCHER__|{topic}", f"Triggering deep research daemon for: {topic}"

    # 2. Strict DAG Execution Trigger
    if clean_input.startswith("!run "):
        dag_name = clean_input[len("!run "):].strip()
        return f"__EXECUTE_DAG__|{dag_name}", f"Initializing DAG workflow: {dag_name}"

    # --- VECTOR 2 PATCH: Active Skill Forge Trigger (Tier 1 JIT) ---
    if clean_input.startswith("!forge "):
        task_description = clean_input[len("!forge "):].strip()
        if not task_description:
            return clean_input, "Error: You must provide a description of the tool to forge."
        return f"__SPAWN_FORGE__|{task_description}", f"Initiating Active Skill Forge for: {task_description}"
    # ---------------------------------------------------------------

    # REMOVED: Auto-stock ticker regex
    # REMOVED: Auto-cortex domain mapping
    
    return clean_input, None
