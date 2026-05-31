import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from application.intent_router import semantic_route, extract_dag_params

def test():
    query = "Run an intelligence brief on Agentic AI breakthroughs"
    route = semantic_route(query)
    print("Route:", route)
    
    if route["intent"] == "execute_dag":
        params = extract_dag_params(query)
        print("Params:", params)

if __name__ == "__main__":
    test()
