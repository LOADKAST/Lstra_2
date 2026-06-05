"""
workflow_runner.py

Example Macro-Skill that demonstrates DAG-based orchestration.
Shows how to combine multiple skills deterministically without LLM routing.

Example workflow: "comprehensive_analysis"
  1. Run live_stocks + live_news in parallel (or sequential, depending on mode)
  2. Pass results to logic_verifier
  3. Generate final synthesis task

This skill uses:
  - skill_bridge: Direct skill-to-skill calling
  - skill_context: Shared context (blackboard) for data passing
"""

import json
from pathlib import Path
from typing import Any, Dict

def _load_skill_bridge():
    """Safely load skill_bridge module."""
    try:
        from skill_bridge import invoke_sibling_skill
        return invoke_sibling_skill
    except ImportError as e:
        print(f"[DEBUG] ImportError loading skill_bridge: {e}")
        return None


def _load_skill_context():
    """Safely load skill_context module."""
    try:
        from skill_context import create_session, context_set, context_get, context_list_keys
        return {
            "create_session": create_session,
            "context_set": context_set,
            "context_get": context_get,
            "context_list_keys": context_list_keys,
        }
    except ImportError as e:
        print(f"[DEBUG] ImportError loading skill_context: {e}")
        return None


def run(args: Dict[str, Any]) -> str:
    """
    Main entry point for workflow orchestration.
    
    Args:
        args: {
            "workflow": "comprehensive_analysis" | "market_analysis" | custom,
            "params": {...},  # Workflow-specific parameters
            "session_id": optional (create new if not provided),
            "parallel": optional (True/False, default False),
        }
    
    Returns:
        JSON string with workflow results and execution trace
    """
    
    payload = args or {}
    workflow_name = str(payload.get("workflow", "comprehensive_analysis")).strip().lower()
    workflow_params = payload.get("params", {})
    session_id = str(payload.get("session_id", "")).strip() or None
    parallel_mode = payload.get("parallel", False)
    
    # Load dependencies
    invoke_sibling_skill = _load_skill_bridge()
    skill_context = _load_skill_context()
    
    if not invoke_sibling_skill:
        return json.dumps({
            "status": "error",
            "reason": "skill_bridge module not available",
        })
    
    if not skill_context:
        return json.dumps({
            "status": "error",
            "reason": "skill_context module not available",
        })
    
    # Create session if not provided
    if not session_id:
        session_id = skill_context["create_session"]()
    
    execution_trace = []
    results = {}
    
    try:
        # ========== WORKFLOW: comprehensive_analysis ==========
        if workflow_name == "comprehensive_analysis":
            stocks_args = workflow_params.get("stocks", {"ticker": "AAPL"})
            news_args = workflow_params.get("news", {"topic": "technology"})

            # Step 1: Gather market data
            execution_trace.append({"step": 1, "action": f"Fetching live stocks for {stocks_args}..."})
            stocks_result = invoke_sibling_skill(
                "live_stocks",
                stocks_args,
                session_id=session_id,
            )
            results["stocks"] = stocks_result
            skill_context["context_set"](session_id, "stocks_data", stocks_result)
            execution_trace.append({"step": 1, "status": "complete", "output_length": len(stocks_result)})
            
            # Step 2: Gather news
            execution_trace.append({"step": 2, "action": f"Fetching live news for {news_args}..."})
            news_result = invoke_sibling_skill(
                "live_news",
                news_args,
                session_id=session_id,
            )
            results["news"] = news_result
            skill_context["context_set"](session_id, "news_data", news_result)
            execution_trace.append({"step": 2, "status": "complete", "output_length": len(news_result)})
            
            # Step 3: Verify logic of combined insights
            execution_trace.append({"step": 3, "action": "Verifying logical consistency..."})
            combined_data = f"Stocks:\n{stocks_result}\n\nNews:\n{news_result}"
            logic_result = invoke_sibling_skill(
                "logic_verifier",
                {"statement": combined_data[:500]},  # Truncate for verification
                session_id=session_id,
            )
            results["logic_check"] = logic_result
            skill_context["context_set"](session_id, "logic_verdict", logic_result)
            execution_trace.append({"step": 3, "status": "complete"})
            
            # Step 4: Generate final verdict
            execution_trace.append({"step": 4, "action": "Synthesizing verdict..."})
            verdict = {
                "stocks_analyzed": len(stocks_result) > 0,
                "news_analyzed": len(news_result) > 0,
                "logic_consistent": "valid" in logic_result.lower(),
                "data_keys_in_context": skill_context["context_list_keys"](session_id),
            }
            results["verdict"] = verdict
            execution_trace.append({"step": 4, "status": "complete"})
        
        # ========== WORKFLOW: market_analysis ==========
        elif workflow_name == "market_analysis":
            execution_trace.append({
                "step": 1,
                "action": "Running market_analysis workflow",
                "note": "Dedicated market analysis: stocks → logic check → summary",
            })
            
            stocks_result = invoke_sibling_skill(
                "live_stocks",
                workflow_params.get("stocks", {"symbol": "NASDAQ"}),
                session_id=session_id,
            )
            results["stocks"] = stocks_result
            skill_context["context_set"](session_id, "market_data", stocks_result)
            
            logic_result = invoke_sibling_skill(
                "logic_verifier",
                {"statement": stocks_result[:300]},
                session_id=session_id,
            )
            results["analysis"] = logic_result
            
            execution_trace.append({"step": 1, "status": "complete"})
        
        # ========== WORKFLOW: unknown ==========
        else:
            from application.dag_executor import DynamicDAGExecutor
            
            dag_file = Path(__file__).resolve().parent.parent / "data" / "dag_templates.json"
            if dag_file.exists():
                with open(dag_file, "r", encoding="utf-8") as f:
                    templates = json.load(f)
                
                if workflow_name in templates:
                    executor = DynamicDAGExecutor(session_id=session_id)
                    # We pass the template dict as a json string that executor expects
                    dag_json_str = json.dumps(templates[workflow_name])
                    
                    execution_trace.append({"step": 1, "action": f"Executing DAG template '{workflow_name}' via DynamicDAGExecutor..."})
                    
                    # Ensure workflow_params is passed to execute_graph for variable interpolation
                    dag_output = executor.execute_graph(dag_json_str, workflow_params)
                    
                    return json.dumps({
                        "status": "success",
                        "workflow": workflow_name,
                        "session_id": session_id,
                        "dag_output": dag_output
                    })
            
            return json.dumps({
                "status": "error",
                "reason": f"Unknown workflow: {workflow_name}",
                "available_workflows": ["comprehensive_analysis", "market_analysis"],
            })
        
        # Build final response
        return json.dumps({
            "status": "success",
            "workflow": workflow_name,
            "session_id": session_id,
            "parallel_mode": parallel_mode,
            "execution_trace": execution_trace,
            "results": results,
            "context_keys": skill_context["context_list_keys"](session_id),
        }, indent=2, ensure_ascii=False)
    
    except (ImportError, RuntimeError, TypeError, ValueError, json.JSONDecodeError) as exc:
        return json.dumps({
            "status": "error",
            "workflow": workflow_name,
            "reason": str(exc),
            "execution_trace": execution_trace,
        })
