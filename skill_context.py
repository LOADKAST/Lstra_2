"""
skill_context.py

Blackboard pattern for shared context between skills within a session.
Allows skills to pin large datasets (web scrapes, PDFs, LLM outputs) without
passing them through JSON arguments, avoiding token limits and parser errors.

Example:
    from skill_context import create_session, context_set, context_get
    
    session_id = create_session()
    context_set(session_id, "web_data", large_text)
    
    result = invoke_sibling_skill("summarizer", {"session_id": session_id})
    # Summarizer reads web_data directly: context_get(session_id, "web_data")
"""

import uuid
from typing import Any, Dict, Optional
from datetime import datetime, timezone

# In-memory blackboard: session_id → {key: value}
_session_blackboard: Dict[str, Dict[str, Any]] = {}

# Metadata: session_id → {"created_at", "last_accessed", "keys_pinned"}
_session_metadata: Dict[str, Dict[str, Any]] = {}


def create_session() -> str:
    """
    Create a new session for skill context sharing.
    
    Returns:
        str: Unique session ID (UUID format)
        
    Example:
        >>> session_id = create_session()
        >>> print(session_id)
        'a1b2c3d4-e5f6-7890-abcd-ef1234567890'
    """
    session_id = str(uuid.uuid4())
    _session_blackboard[session_id] = {}
    _session_metadata[session_id] = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "last_accessed": datetime.now(timezone.utc).isoformat(),
        "keys_pinned": 0,
    }
    return session_id


def context_set(session_id: str, key: str, data: Any) -> bool:
    """
    Pin data to the shared context (blackboard) for this session.
    
    Args:
        session_id: Session ID created by create_session()
        key: Context key (e.g., "web_data", "findings", "summary")
        data: Any Python object (will be stored in-memory)
        
    Returns:
        bool: True if successful, False if session not found
        
    Example:
        >>> session_id = create_session()
        >>> context_set(session_id, "findings", {"confidence": 0.9, "text": "..."})
        True
    """
    if session_id not in _session_blackboard:
        return False
    
    _session_blackboard[session_id][key] = data
    _session_metadata[session_id]["last_accessed"] = datetime.now(timezone.utc).isoformat()
    _session_metadata[session_id]["keys_pinned"] = len(_session_blackboard[session_id])
    return True


def context_get(session_id: str, key: str, default: Any = None) -> Any:
    """
    Retrieve data from the shared context (blackboard).
    
    Args:
        session_id: Session ID
        key: Context key to retrieve
        default: Default value if key not found
        
    Returns:
        The stored data, or default if not found
        
    Example:
        >>> web_data = context_get(session_id, "web_data", default="")
        >>> print(web_data)
        '<!DOCTYPE html>...'
    """
    if session_id not in _session_blackboard:
        return default
    
    _session_metadata[session_id]["last_accessed"] = datetime.now(timezone.utc).isoformat()
    return _session_blackboard[session_id].get(key, default)


def context_list_keys(session_id: str) -> list:
    """
    List all keys pinned in a session's context.
    
    Args:
        session_id: Session ID
        
    Returns:
        List of keys, or empty list if session not found
        
    Example:
        >>> keys = context_list_keys(session_id)
        >>> print(keys)
        ['web_data', 'findings', 'summary']
    """
    if session_id not in _session_blackboard:
        return []
    
    return list(_session_blackboard[session_id].keys())


def context_clear_key(session_id: str, key: str) -> bool:
    """
    Delete a single key from the session's context.
    
    Args:
        session_id: Session ID
        key: Key to delete
        
    Returns:
        bool: True if key existed and was deleted, False otherwise
    """
    if session_id not in _session_blackboard:
        return False
    
    if key in _session_blackboard[session_id]:
        del _session_blackboard[session_id][key]
        _session_metadata[session_id]["keys_pinned"] = len(_session_blackboard[session_id])
        return True
    
    return False


def session_clear(session_id: str) -> bool:
    """
    Clear all context data for a session.
    
    Args:
        session_id: Session ID
        
    Returns:
        bool: True if session existed and was cleared
    """
    if session_id not in _session_blackboard:
        return False
    
    _session_blackboard[session_id].clear()
    _session_metadata[session_id]["keys_pinned"] = 0
    return True


def session_delete(session_id: str) -> bool:
    """
    Completely remove a session from the blackboard (cleanup).
    
    Args:
        session_id: Session ID
        
    Returns:
        bool: True if session existed and was deleted
    """
    if session_id not in _session_blackboard:
        return False
    
    del _session_blackboard[session_id]
    del _session_metadata[session_id]
    return True


def get_session_info(session_id: str) -> Optional[Dict[str, Any]]:
    """
    Get metadata about a session (creation time, keys pinned, etc).
    
    Args:
        session_id: Session ID
        
    Returns:
        Dict with metadata, or None if session not found
        
    Example:
        >>> info = get_session_info(session_id)
        >>> print(info)
        {
            'created_at': '2026-05-28T12:34:56.789000+00:00',
            'last_accessed': '2026-05-28T12:35:10.123000+00:00',
            'keys_pinned': 3
        }
    """
    return _session_metadata.get(session_id)


def get_all_sessions() -> list:
    """
    Get list of all active session IDs (for monitoring/cleanup).
    
    Returns:
        List of active session IDs
    """
    return list(_session_blackboard.keys())


def cleanup_old_sessions(max_age_seconds: int = 3600) -> int:
    """
    Remove sessions older than max_age_seconds (default 1 hour).
    Useful for preventing memory leaks in long-running systems.
    
    Args:
        max_age_seconds: Max age in seconds (default 3600 = 1 hour)
        
    Returns:
        int: Number of sessions cleaned up
        
    Example:
        >>> cleaned = cleanup_old_sessions(max_age_seconds=1800)
        >>> print(f"Cleaned up {cleaned} old sessions")
    """
    
    now = datetime.now(timezone.utc)
    to_delete = []
    
    for session_id, metadata in _session_metadata.items():
        try:
            last_accessed = datetime.fromisoformat(metadata["last_accessed"])
            age = (now - last_accessed).total_seconds()
            
            if age > max_age_seconds:
                to_delete.append(session_id)
        except (ValueError, KeyError):
            # If metadata is malformed, mark for deletion
            to_delete.append(session_id)
    
    for session_id in to_delete:
        session_delete(session_id)
    
    return len(to_delete)
