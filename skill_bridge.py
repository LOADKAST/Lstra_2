"""
skill_bridge.py

Direct skill-to-skill calling with recursion guard and session context support.
Allows deterministic chaining without going back to the LLM router.

Example:
    from skill_bridge import invoke_sibling_skill
    result = invoke_sibling_skill("logic_verifier", {"data": findings}, session_id="abc123")
"""

import threading
from typing import Any, Dict, Optional

# Thread-local storage to track call depth across nested skill executions
_local = threading.local()


def invoke_sibling_skill(
    skill_name: str,
    args: Optional[Dict[str, Any]] = None,
    *,
    session_id: Optional[str] = None,
    max_depth: int = 3,
) -> str:
    """
    Call another skill directly, with recursion guard and session context.
    
    Args:
        skill_name: Name of the skill to invoke (must exist in skill_factory)
        args: Skill arguments as dict
        session_id: Optional session ID for shared context (blackboard)
        max_depth: Maximum nesting depth (default 3) to prevent infinite loops
        
    Returns:
        str: Skill output (formatted same as skill_factory.run_skill)
        
    Raises:
        RuntimeError: If max_depth exceeded or skill not found
        
    Example:
        >>> result = invoke_sibling_skill("research_agent", {"topic": "AI"}, session_id="s1")
        >>> logic_check = invoke_sibling_skill("logic_verifier", {"data": result}, session_id="s1")
    """
    
    # Initialize thread-local depth tracker if needed
    if not hasattr(_local, 'depth'):
        _local.depth = 0
    if not hasattr(_local, 'chain'):
        _local.chain = []
    
    # Check recursion depth
    if _local.depth >= max_depth:
        chain_str = " → ".join(_local.chain + [skill_name])
        return (
            f"[ERROR] Skill chain exceeded max depth of {max_depth}. "
            f"Chain: {chain_str}"
        )
    
    # Import here to avoid circular imports
    try:
        from skill_factory import run_skill
    except ImportError:
        return "[ERROR] skill_factory module not found."
    
    try:
        # Track call depth and chain
        _local.depth += 1
        _local.chain.append(skill_name)
        
        # If session_id provided, inject it into args for skill to use
        payload = args or {}
        if session_id:
            payload = {**payload, "_session_id": session_id}
        
        # Log the bridge call for debugging
        depth_indent = "  " * (_local.depth - 1)
        chain_display = " → ".join(_local.chain)
        print(f"{depth_indent}[BRIDGE] Call chain: {chain_display}")
        
        # Execute the skill (with a 90-second timeout for heavy LLM tasks)
        result = run_skill(skill_name, payload, timeout_seconds=90)
        return result
        
    except (ImportError, RuntimeError, TypeError, ValueError) as exc:
        return f"[ERROR] Skill bridge failed for '{skill_name}': {exc}"
        
    finally:
        # Always decrement depth and pop from chain
        _local.depth -= 1
        if _local.chain:
            _local.chain.pop()


def reset_call_stack() -> None:
    """Reset the call stack (useful for testing or session cleanup)."""
    if hasattr(_local, 'depth'):
        _local.depth = 0
    if hasattr(_local, 'chain'):
        _local.chain = []


def get_call_depth() -> int:
    """Get current call depth for monitoring/debugging."""
    return getattr(_local, 'depth', 0)


def get_call_chain() -> list:
    """Get current call chain as list of skill names."""
    return getattr(_local, 'chain', []).copy()
