import ast
import json
import threading
import time
import psutil
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from infrastructure.llm_client import client as shared_client, OpenAIError
from routing_weights import process_feedback_and_decay

LEDGER_LOCK = threading.Lock()
OPENAI_TIMEOUT_SECONDS = 60.0
OPENAI_MAX_RETRIES = 0


def _ensure_ledger_exists(ledger_path: Path) -> None:
    if not ledger_path.exists():
        ledger_path.write_text("[]", encoding="utf-8")

def _check_gpu_safe() -> bool:
    """Queries NVIDIA GPU for VRAM, Utilization, and Temperature."""
    import subprocess
    try:
        # Fetch memory.used, memory.total, utilization.gpu, temperature.gpu
        result = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.used,memory.total,utilization.gpu,temperature.gpu", "--format=csv,nounits,noheader"], 
            encoding="utf-8",
            timeout=2
        )
        used, total, util, temp = map(int, result.strip().split(','))
        vram_percent = (used / total) * 100
        
        # Abort if VRAM > 85%, 3D Utilization > 80%, or Temp > 80C
        if vram_percent >= 85.0 or util >= 80 or temp >= 80:
            print(f"[DREAM GOVERNOR] GPU busy or too hot (VRAM: {vram_percent:.1f}%, Util: {util}%, Temp: {temp}C). Aborting.")
            return False
            
        return True 
    except Exception:
        # Fallback to True if no NVIDIA GPU is detected or command fails
        return True 

def _is_safe_to_dream() -> bool:
    """Compute Governor: Prevents background tasks from crashing the host OS."""
    try:
        cpu_load = psutil.cpu_percent(interval=1)
        mem_info = psutil.virtual_memory()
        
        # Abort if CPU is over 85% or RAM is over 90% utilized
        if cpu_load > 85.0 or mem_info.percent > 90.0:
            return False
            
        # Abort if GPU is overloaded or running too hot
        if not _check_gpu_safe():
            return False
            
        return True
    except Exception as e:
        print(f"[DREAM GOVERNOR ERROR] {e}")
        return False


def load_ledger_entries(ledger_path: Path) -> List[Dict[str, Any]]:
    _ensure_ledger_exists(ledger_path)
    with LEDGER_LOCK:
        try:
            data = json.loads(ledger_path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
            return []
        except (OSError, json.JSONDecodeError, ValueError):
            return []


def save_ledger_entries(ledger_path: Path, entries: List[Dict[str, Any]]) -> None:
    _ensure_ledger_exists(ledger_path)
    with LEDGER_LOCK:
        ledger_path.write_text(
            json.dumps(entries, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


class DreamMonitor:
    """Background daemon that performs one self-reflection cycle per idle block."""

    def __init__(
        self,
        ledger_path: Optional[Path] = None,
        idle_seconds: int = 600,
        check_interval_seconds: int = 5,
    ) -> None:
        if ledger_path:
            self.ledger_path = ledger_path
        else:
            WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
            self.ledger_path = WORKSPACE_ROOT / "data" / "episodic_ledger.json"
        self.idle_seconds = idle_seconds
        self.check_interval_seconds = check_interval_seconds
        self.last_activity_time = time.time()
        self.has_dreamed_this_session = False
        self._state_lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._client = shared_client
        _ensure_ledger_exists(self.ledger_path)

    def start(self) -> None:
        """Start the background daemon monitor thread."""
        with self._state_lock:
            if self._thread and self._thread.is_alive():
                return
            self._thread = threading.Thread(
                target=self._monitor_loop,
                daemon=True,
                name="DreamMonitor",
            )
            self._thread.start()

    def update_activity(self) -> None:
        """Reset idle timer and unlock dreaming for the next idle block."""
        with self._state_lock:
            self.last_activity_time = time.time()
            self.has_dreamed_this_session = False

    def _monitor_loop(self) -> None:
        has_warned_load = False
        while True:
            time.sleep(self.check_interval_seconds)
            with self._state_lock:
                idle_for = time.time() - self.last_activity_time
                already_dreamed = self.has_dreamed_this_session
                if idle_for < self.idle_seconds:
                    has_warned_load = False

            if idle_for >= self.idle_seconds and not already_dreamed:
                if _is_safe_to_dream():
                    print("\n[DREAM MODE] Hardware homeostasis confirmed. Initiating Dream cycles...")
                    
                    # 1. Cognitive Self-Reflection Cycle
                    self.run_dream_cycle()
                    
                    # 2. Skill Auto-Correction Cycle
                    try:
                        from application.auto_coder import AutoCoder
                        coder = AutoCoder()
                        coder.run_auto_correction_cycle()
                    except Exception as e:
                        print(f"[DREAM MODE] AutoCoder cycle failed: {e}")
                        
                    # --- ASTRA 4.0: SKILL FORGE CYCLE ---
                    try:
                        from application.skill_forge import SkillForge
                        forge = SkillForge()
                        forge.run_forge_cycle()
                    except Exception as e:
                        print(f"[DREAM MODE] Skill Forge cycle failed: {e}")
                    # ------------------------------------
                        
                    # 3. Predictive Pre-Caching Cycle
                    try:
                        from application.predictive_engine import PredictiveEngine
                        chrono = PredictiveEngine(target_hour=4)
                        import threading
                        threading.Thread(target=chrono.run_predictive_schedules, daemon=True, name="PredictiveEngine").start()
                    except Exception as e:
                        print(f"[DREAM MODE] PredictiveEngine cycle failed: {e}")
                        

                else:
                    if not has_warned_load:
                        print("\n[DREAM MODE] Heavy OS load detected. Deferring cognitive cycles.")
                        has_warned_load = True

    def _parse_triple(self, raw_content: str) -> Optional[Dict[str, str]]:
        cleaned = raw_content.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.strip("`")
            if cleaned.startswith("json"):
                cleaned = cleaned[len("json") :].strip()

        parsed: Any
        try:
            parsed = json.loads(cleaned)
        except (json.JSONDecodeError, TypeError, ValueError):
            try:
                parsed = ast.literal_eval(cleaned)
            except (ValueError, SyntaxError):
                return None

        if not isinstance(parsed, dict):
            return None

        subject = str(parsed.get("subject", "")).strip()
        predicate = str(parsed.get("predicate", "")).strip()
        obj = str(parsed.get("object", "")).strip()

        if not (subject and predicate and obj):
            return None

        return {
            "subject": subject,
            "predicate": predicate,
            "object": obj,
        }

    def _generate_reflection_triple(
        self,
        recent_entries: List[Dict[str, Any]],
    ) -> Dict[str, str]:
        system_prompt = (
            "You are in Dream Mode analyzing your own operational ledger. Review the "
            "summaries and key facts. Pinpoint any instances of tool failures, loop locks, "
            "or lazy completion shortcuts. Generate exactly one highly targeted relationship "
            "triple to correct your future execution behavior, formatted strictly as JSON: "
            "{'subject': 'A_BOT', 'predicate': 'must_remember', 'object': 'description of the strict rule'}."
        )

        try:
            response = self._client.chat.completions.create(
                model="local-model",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {
                        "role": "user",
                        "content": json.dumps(recent_entries, ensure_ascii=False),
                    },
                ],
                temperature=0,
                max_tokens=220,
                timeout=OPENAI_TIMEOUT_SECONDS,
            )
            content = response.choices[0].message.content or ""
            parsed_triple = self._parse_triple(content)
            if parsed_triple:
                return parsed_triple
        except (OpenAIError, json.JSONDecodeError, TypeError, ValueError, RuntimeError):
            pass

        return {
            "subject": "A_BOT",
            "predicate": "must_remember",
            "object": "When an execution plan exists, run the required tools before finalizing.",
        }

    def run_dream_cycle(self) -> None:
        """Run one background self-reflection pass and append a corrective triple."""
        print("[DREAM MODE] System idle for 10 minutes. Initiating self-reflection protocol...")

        try:
            entries = load_ledger_entries(self.ledger_path)
            recent_entries = entries[-3:]
            triple = self._generate_reflection_triple(recent_entries)

            # --- Deduplication Guard ---
            # Prevent appending near-identical reflection triples that pollute
            # the episodic ledger.  Compare the new triple's 'object' against
            # the last few entries' relation objects.
            new_obj = triple.get("object", "").strip().lower()
            if new_obj and entries:
                for prev_entry in entries[-5:]:
                    prev_relations = prev_entry.get("relations", [])
                    if isinstance(prev_relations, list):
                        for prev_rel in prev_relations:
                            if isinstance(prev_rel, dict):
                                prev_obj = str(prev_rel.get("object", "")).strip().lower()
                                if prev_obj == new_obj:
                                    print("[DREAM MODE] Skipping duplicate reflection (already in ledger).")
                                    return
            # --- End Deduplication Guard ---

            dream_entry = {
                "timestamp": datetime.utcnow().isoformat() + "Z",
                "summary": "Dream Mode self-reflection analysis.",
                "key_facts": [],
                "relations": [triple],
            }
            entries.append(dream_entry)
            save_ledger_entries(self.ledger_path, entries)
            cycle_stats = process_feedback_and_decay()
            print(
                "[DREAM MODE] Processed routing telemetry "
                f"(events={cycle_stats.get('processed_events', 0)}, "
                f"positive={cycle_stats.get('positive_updates', 0)}, "
                f"negative={cycle_stats.get('negative_updates', 0)}, "
                f"boosted={cycle_stats.get('boosted_updates', 0)}, "
                f"purged={cycle_stats.get('purged_entries', 0)})."
            )


        finally:
            with self._state_lock:
                self.has_dreamed_this_session = True
