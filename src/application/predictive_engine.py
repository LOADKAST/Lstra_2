import json
from datetime import datetime
from pathlib import Path

from application.dag_executor import DynamicDAGExecutor

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = WORKSPACE_ROOT / "data"
DROPZONE_DIR = DATA_DIR / "cortex_dropzone"
PREDICTIVE_STATE_FILE = DATA_DIR / "last_predictive_run.json"
DAG_TEMPLATES_FILE = DATA_DIR / "dag_templates.json"


class PredictiveEngine:
    """
    Chronos Scheduler for Predictive Pre-Caching.
    Fires high-latency operations in the background while the user is asleep.
    """

    def __init__(self, target_hour: int = 4) -> None:
        self.target_hour = target_hour
        self.dropzone_dir = DROPZONE_DIR
        self.state_file = PREDICTIVE_STATE_FILE
        self.dropzone_dir.mkdir(parents=True, exist_ok=True)

    def _has_precached_today(self) -> bool:
        if not self.state_file.exists():
            return False

        try:
            state = json.loads(self.state_file.read_text(encoding="utf-8"))
            last_run_str = state.get("last_run_date")
            if last_run_str:
                last_run = datetime.fromisoformat(last_run_str).date()
                today = datetime.now().date()
                return last_run == today
        except (json.JSONDecodeError, ValueError):
            pass
        return False

    def _mark_precached(self) -> None:
        state = {"last_run_date": datetime.now().date().isoformat()}
        self.state_file.write_text(json.dumps(state, indent=2), encoding="utf-8")

    def run_predictive_schedules(self) -> None:
        """Called by the DreamMonitor after hardware homeostasis is confirmed."""
        now = datetime.now()

        # Only trigger if it's past or exactly at the target hour (e.g. 4 AM to 11 AM)
        # We don't want to miss it if the PC was asleep exactly at 4:00 AM.
        if self.target_hour <= now.hour < 12:
            if not self._has_precached_today():
                print(
                    f"[PREDICTIVE ENGINE] 0{self.target_hour}:00 Chronos Trigger activated. "
                    "Pre-caching Morning Brief..."
                )
                self._execute_morning_brief(now)
                self._mark_precached()

    def _execute_morning_brief(self, current_time: datetime) -> None:
        if not DAG_TEMPLATES_FILE.exists():
            print(f"[PREDICTIVE ENGINE] Failed: {DAG_TEMPLATES_FILE} not found.")
            return

        try:
            templates = json.loads(DAG_TEMPLATES_FILE.read_text(encoding="utf-8"))
            morning_brief_dag = templates.get("morning_brief")
            if not morning_brief_dag:
                print("[PREDICTIVE ENGINE] 'morning_brief' not found in dag_templates.")
                return

            executor = DynamicDAGExecutor(session_id="predictive_cache")

            # Fallback parameters in case the DAG variables are not strictly defined
            params = {"target_topic": "General Market", "query": "latest news"}

            # Execute the graph silently
            report_content = executor.execute_graph(json.dumps(morning_brief_dag), params=params)

            if not report_content:
                report_content = "Morning Brief DAG executed, but output was empty."

            filename = f"Predictive_Morning_Brief_{current_time.strftime('%Y%m%d')}.md"
            filepath = self.dropzone_dir / filename

            # Format the output payload for the CortexWatcher
            final_md = (
                f"# Predictive Morning Brief - {current_time.strftime('%Y-%m-%d')}\n\n"
                f"*(Pre-cached by Astra_2 Predictive Engine at {current_time.strftime('%H:%M:%S')})*\n\n"
                f"```text\n{report_content}\n```\n"
            )

            # Atomic swap to prevent CortexWatcher race conditions
            import os
            temp_path = filepath.with_suffix(".tmp")
            temp_path.write_text(final_md, encoding="utf-8")
            os.replace(temp_path, filepath)

            print(f"[PREDICTIVE ENGINE] Successfully dropped {filename} into cortex_dropzone.")

        except Exception as e:
            print(f"[PREDICTIVE ENGINE] Failed to pre-cache Morning Brief: {e}")
