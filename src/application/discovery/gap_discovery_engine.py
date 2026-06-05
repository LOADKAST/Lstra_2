import datetime
from pathlib import Path
from typing import List, Dict, Any
from infrastructure.cortex_db import CortexGraphDB

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent.parent
BUDGET_LOG = WORKSPACE_ROOT / "data" / "budget_tracker.json"

class GapDiscoveryEngine:
    """
    Autonomous Telemetry Gap Discovery Engine.
    Detects information gaps in the graph and triggers background research.
    """
    DAILY_BUDGET_LIMIT = 1.00  # USD

    def __init__(self, db: CortexGraphDB):
        self.db = db
        self.allowed_domains = ["wikipedia.org", "arxiv.org", "bloomberg.com"]
        self._ensure_budget_log()

    def _ensure_budget_log(self):
        if not BUDGET_LOG.exists():
            BUDGET_LOG.parent.mkdir(parents=True, exist_ok=True)
            import json
            with open(BUDGET_LOG, "w") as f:
                json.dump({"date": str(datetime.date.today()), "spent": 0.0}, f)

    def _check_budget(self, estimated_cost: float) -> bool:
        """Financial Leash: Enforce strict daily token/dollar cap."""
        import json
        with open(BUDGET_LOG, "r") as f:
            data = json.load(f)

        today = str(datetime.date.today())
        if data["date"] != today:
            data = {"date": today, "spent": 0.0}

        if data["spent"] + estimated_cost > self.DAILY_BUDGET_LIMIT:
            print(f"[DISCOVERY ENGINE] Budget ceiling hit. Halting autonomous loop.")
            return False

        # Apply cost
        data["spent"] += estimated_cost
        with open(BUDGET_LOG, "w") as f:
            json.dump(data, f)
        return True

    def calculate_node_density(self, node: str) -> float:
        """Evaluate graph context density around a node."""
        with self.db._lock:
            if not self.db.graph.has_node(node):
                return 0.0
            
            in_degree = self.db.graph.in_degree(node)
            out_degree = self.db.graph.out_degree(node)
            return float(in_degree + out_degree)

    def flag_gaps_and_research(self, recent_topics: List[str]):
        """
        Triggered asynchronously based on user telemetry.
        Identifies sparse topics and triggers safe-domain web search.
        """
        for topic in recent_topics:
            density = self.calculate_node_density(topic)
            if density < 2.0:
                print(f"[DISCOVERY ENGINE] Anomaly detected: Sparse knowledge for '{topic}'. Density: {density}")
                
                # Assume a web search tool costs $0.05
                if self._check_budget(estimated_cost=0.05):
                    self._enqueue_research_task(topic)
                else:
                    break

    def _enqueue_research_task(self, topic: str):
        """
        Domain Lockdown: Enqueues a web search restricted to allowed domains.
        """
        domain_query = " OR ".join([f"site:{d}" for d in self.allowed_domains])
        search_query = f"{topic} ({domain_query})"
        print(f"[DISCOVERY ENGINE] Enqueueing background research: {search_query}")
        
        # In a full implementation, this would send a task to a celery queue or a local asyncio task pool.
        # For Astra_2, we can drop a command file or invoke the skill directly.
        # Example: run_skill("web_search_skill", {"query": search_query})
