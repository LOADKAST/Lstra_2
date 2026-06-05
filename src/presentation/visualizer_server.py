import os
import json
import threading
import uvicorn
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse

from infrastructure.cortex_db import CortexGraphDB

app = FastAPI(title="Cortex Visualizer UI")
db_instance = None


@app.get("/", response_class=HTMLResponse)
def get_dashboard():
    """Serves the static index.html dashboard."""
    current_dir = os.path.dirname(os.path.abspath(__file__))
    html_path = os.path.join(current_dir, "index.html")
    
    if not os.path.exists(html_path):
        return HTMLResponse("<h1>Error: index.html not found</h1>", status_code=404)
        
    with open(html_path, "r", encoding="utf-8") as f:
        return f.read()


@app.get("/api/graph")
def get_graph():
    """Returns the live NetworkX graph exported as D3-compatible JSON."""
    if not db_instance:
        return JSONResponse({"nodes": [], "links": []})
    
    try:
        payload = json.loads(db_instance.export_d3_json())
        return JSONResponse(payload)
    except Exception as e:
        print(f"[VISUALIZER] Error exporting graph: {e}")
        return JSONResponse({"nodes": [], "links": []}, status_code=500)


def start_visualizer(db: CortexGraphDB, port: int = 8081) -> None:
    """Spins up the FastAPI server in a background daemon thread."""
    global db_instance
    db_instance = db
    
    def run_server():
        try:
            # log_level="error" prevents HTTP requests from spamming the CLI loop
            uvicorn.run(app, host="127.0.0.1", port=port, log_level="error")
        except Exception as e:
            print(f"[VISUALIZER] Failed to start Uvicorn: {e}")
            
    t = threading.Thread(target=run_server, daemon=True, name="VisualizerServer")
    t.start()
    print(f"[SYSTEM] Cortex Visualizer running. Open http://127.0.0.1:{port} in your browser.")
