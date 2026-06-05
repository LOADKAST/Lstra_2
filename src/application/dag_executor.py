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

    def _inject_variables(self, args: dict, params: dict) -> dict:
        """
        Recursively scans DAG arguments and injects runtime parameters.
        Supports standard {{var}} and fallback {{var|default}} syntax.
        """
        injected = {}
        # Matches {{var_name}} or {{var_name|default_value}}
        pattern = re.compile(r"\{\{([^}]+)\}\}")
        
        for key, value in args.items():
            if isinstance(value, str):
                def replacer(match):
                    inner = match.group(1).strip()
                    if "|" in inner:
                        var_name, default_val = inner.split("|", 1)
                        # Return param if it exists, otherwise use fallback
                        return str(params.get(var_name.strip(), default_val.strip()) or default_val.strip())
                    # Return param, fallback to empty string if missing
                    return str(params.get(inner, ""))
                
                # Apply the regex substitution
                injected[key] = pattern.sub(replacer, value)
                
            elif isinstance(value, dict):
                # Recursively handle nested argument dictionaries
                injected[key] = self._inject_variables(value, params)
            elif isinstance(value, list):
                # Handle lists of strings/dicts if any exist
                injected[key] = [
                    self._inject_variables(item, params) if isinstance(item, dict) 
                    else pattern.sub(replacer, item) if isinstance(item, str) 
                    else item for item in value
                ]
            else:
                injected[key] = value
                
        return injected

    def execute_graph(self, dag_json: str, params: dict = None) -> str:
        try:
            graph = json.loads(dag_json)
            steps: List[Dict[str, Any]] = graph.get("steps", [])
        except json.JSONDecodeError as e:
            return f"[DAG ERROR] Invalid graph JSON: {e}"

        trace = ["=== DAG EXECUTION TRACE ==="]
        
        params = params or {}
        
        for step in steps:
            name = step.get("name")
            skill = step.get("skill")
            raw_args = step.get("args", {})
            
            trace.append(f"\n[STEP: {name}] Resolving and executing '{skill}'...")
            
            # Inject session context and resolve variable chaining
            ready_args = self._inject_variables(raw_args, params)
            resolved_args = self._resolve_references(ready_args)
            resolved_args["_session_id"] = self.session_id
            
            try:
                # Call the skill factory layer
                output = run_skill(skill, resolved_args, timeout_seconds=300)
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
