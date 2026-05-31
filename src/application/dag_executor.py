import json
import re
from typing import Dict, Any, List
import sys
from pathlib import Path

# Ensure root is in path so we can import skill_factory
WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

from skill_factory import run_skill

class DynamicDAGExecutor:
    """Executes a JSON-defined Directed Acyclic Graph of skills safely."""
    
    def __init__(self, session_id: str):
        self.session_id = session_id
        self.results: Dict[str, Any] = {}
        
    def _resolve_references(self, args: Dict[str, Any]) -> Dict[str, Any]:
        """Replaces syntax like {{step_name.output}} with actual historical data."""
        resolved = {}
        for key, value in args.items():
            if isinstance(value, str):
                match = re.search(r"\{\{([^}]+)\}\}", value)
                if match:
                    ref_path = match.group(1).strip().split(".")
                    step_ref = ref_path[0]
                    if step_ref in self.results:
                        # Simple replacement or extraction from dict if structured
                        resolved[key] = value.replace(match.group(0), str(self.results[step_ref]))
                    else:
                        resolved[key] = value
                else:
                    resolved[key] = value
            elif isinstance(value, dict):
                resolved[key] = self._resolve_references(value)
            else:
                resolved[key] = value
        return resolved

    def execute_graph(self, dag_json: str) -> str:
        try:
            graph = json.loads(dag_json)
            steps: List[Dict[str, Any]] = graph.get("steps", [])
        except json.JSONDecodeError as e:
            return f"[DAG ERROR] Invalid graph JSON: {e}"

        trace = ["=== DAG EXECUTION TRACE ==="]
        
        for step in steps:
            name = step.get("name")
            skill = step.get("skill")
            raw_args = step.get("args", {})
            
            trace.append(f"\n[STEP: {name}] Resolving and executing '{skill}'...")
            
            # Inject session context and resolve variable chaining
            resolved_args = self._resolve_references(raw_args)
            resolved_args["_session_id"] = self.session_id
            
            try:
                # Call the skill factory layer directly
                output = run_skill(skill, resolved_args)
                self.results[name] = output
                trace.append(f"  ↳ Success. Output sample: {str(output)[:120]}...")
            except Exception as e:
                trace.append(f"  ↳ ❌ CRITICAL FAILURE at step '{name}': {e}")
                return "\n".join(trace) + f"\n\n[DAG ABORTED] Pipeline halted due to step failure."

        trace.append("\n===========================\n")
        
        # Guard in case of empty graph
        if not steps:
            return "\n".join(trace) + "\nNo steps executed."
            
        trace.append(f"Final Combined Output:\n{self.results.get(steps[-1]['name'])}")
        return "\n".join(trace)
