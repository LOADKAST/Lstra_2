import threading
import time

_llm_semaphore = threading.Semaphore(1)
_llm_busy = False
_user_waiting = False

def set_user_waiting(waiting: bool) -> None:
    global _user_waiting
    _user_waiting = waiting

def acquire_llm_lock(blocking: bool = True, priority: str = "daemon") -> bool:
    """Acquires the Global Cognitive Lock."""
    global _llm_busy
    global _user_waiting
    
    if priority == "daemon":
        # Foreground Interrupt: Yield if the user is waiting for the LLM
        while _user_waiting:
            time.sleep(0.5)
            
    acquired = _llm_semaphore.acquire(blocking=blocking)
    if acquired:
        _llm_busy = True
    return acquired

def release_llm_lock() -> None:
    """Releases the Global Cognitive Lock."""
    global _llm_busy
    _llm_busy = False
    _llm_semaphore.release()

def is_llm_busy() -> bool:
    """Returns True if the Orchestrator is currently monopolizing the LLM."""
    return _llm_busy
