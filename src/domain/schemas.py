from typing import Dict, Any, List
from pydantic import BaseModel, Field

# ---------------------------------------------------------
# ASTRA 2.0 - NATIVE TOOL ORCHESTRATION SCHEMAS
# ---------------------------------------------------------

class WebSearchArgs(BaseModel):
    model_config = {"strict": True}
    
    query: str = Field(
        ..., 
        description="The exact search string to look up online. Be specific."
    )
    max_results: int = Field(
        default=3, 
        ge=1,
        le=10,
        description="Maximum number of results to return. Keep under 5 to prevent context window overflow."
    )

class QueryCortexArgs(BaseModel):
    model_config = {"strict": True}
    query: str = Field(
        ..., 
        description="The natural language query to search the user's local Cortex Knowledge Graph and file database."
    )

class TraverseGraphArgs(BaseModel):
    model_config = {"strict": True}
    concept_a: str = Field(
        ..., 
        description="The starting concept or entity in the knowledge graph."
    )
    concept_b: str = Field(
        ..., 
        description="The target concept or entity to find a logical path to."
    )

class RunPythonArgs(BaseModel):
    model_config = {"strict": True}
    task_description: str = Field(
        ..., 
        description="A detailed, step-by-step description of the python script required. The system will autonomously write and execute the code."
    )

class RunSkillArgs(BaseModel):
    model_config = {"strict": True}
    skill_name: str = Field(
        ..., 
        description="The exact name of the python skill to execute (e.g., 'workflow_runner', 'live_stocks', 'financial_auditor')."
    )
    args: Dict[str, Any] = Field(
        default_factory=dict, 
        description="A JSON dictionary of arguments to pass into the specific skill."
    )

def get_astra_tools_schema() -> List[Dict[str, Any]]:
    """
    Dynamically generates the strict OpenAI 'tools' array specification
    using Pydantic's internal JSON schema compiler.
    """
    return [
        {
            "type": "function",
            "function": {
                "name": "web_search",
                "description": "Perform a web search to find current, grounded live data.",
                "parameters": WebSearchArgs.model_json_schema()
            }
        },
        {
            "type": "function",
            "function": {
                "name": "query_cortex",
                "description": "Search the semantic contents of the local Cortex Knowledge Graph. DO NOT use this to list physical OS directories.",
                "parameters": QueryCortexArgs.model_json_schema()
            }
        },
        {
            "type": "function",
            "function": {
                "name": "traverse_graph",
                "description": "Trace logical relationships and connect the dots between two concepts in the Cortex Knowledge Graph.",
                "parameters": TraverseGraphArgs.model_json_schema()
            }
        },
        {
            "type": "function",
            "function": {
                "name": "run_python",
                "description": "Write and execute a Python script. Use this to perform calculations, automate tasks, or interact with the physical local OS file system (e.g., listing directory contents with os.listdir).",
                "parameters": RunPythonArgs.model_json_schema()
            }
        },
        {
            "type": "function",
            "function": {
                "name": "run_skill",
                "description": "Execute a predefined system skill or multi-step workflow.",
                "parameters": RunSkillArgs.model_json_schema()
            }
        }
    ]
