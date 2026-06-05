import time
import zipfile
import json
from pathlib import Path
from infrastructure.cortex_db import CortexGraphDB

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent.parent
ARCHIVE_DIR = WORKSPACE_ROOT / "data" / "archive"

class LifecycleManager:
    """
    Temporal Tiered-Storage Lifecycle Manager.
    Implements Adaptive Decay Function to manage node hotness and offload cold data.
    """
    HOTNESS_THRESHOLD = 20.0
    
    # Decay weights
    W1_RECENCY = 0.5
    W2_FREQUENCY = 10.0
    W_IMPORTANCE = 1000.0  # Core data immunity

    def __init__(self, db: CortexGraphDB):
        self.db = db
        ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)

    def _calculate_hotness(self, frequency: int, recency: int, importance: int) -> float:
        """
        Hotness = w1 * (Recency_Score) + w2 * Frequency + w3 * Importance
        """
        current_time = int(time.time())
        age_seconds = current_time - recency
        
        # Simple recency score: closer to 0 age -> higher score. 
        # Decay exponentially over 30 days (2592000 seconds)
        recency_score = max(0.0, 1.0 - (age_seconds / 2592000.0)) * 100
        
        return (self.W1_RECENCY * recency_score) + (self.W2_FREQUENCY * frequency) + (self.W_IMPORTANCE * importance)

    def perform_lifecycle_sweep(self):
        print("[LIFECYCLE MANAGER] Starting tiered-storage decay sweep...")
        cold_nodes = []
        
        with self.db._lock:
            for node, data in list(self.db.graph.nodes(data=True)):
                frequency = data.get("frequency", 1)
                recency = data.get("recency", int(time.time()))
                importance = data.get("importance_flag", 0)
                
                hotness = self._calculate_hotness(frequency, recency, importance)
                
                if hotness < self.HOTNESS_THRESHOLD:
                    cold_nodes.append(node)

            if not cold_nodes:
                print("[LIFECYCLE MANAGER] No cold nodes detected.")
                return

            archive_payload = {"timestamp": int(time.time()), "nodes": []}
            
            for node in cold_nodes:
                # Capture node data and its edges for cold storage
                node_data = self.db.graph.nodes[node]
                edges = list(self.db.graph.edges(node, data=True)) + list(self.db.graph.in_edges(node, data=True))
                
                archive_payload["nodes"].append({
                    "id": node,
                    "data": node_data,
                    "edges": edges
                })
                
                # Delete from ChromaDB
                try:
                    self.db.collection.delete(ids=[node])
                except Exception as e:
                    print(f"[LIFECYCLE ERROR] Failed to drop node {node} from Chroma: {e}")
                
                # Delete from NetworkX
                self.db.graph.remove_node(node)
                print(f"[LIFECYCLE MANAGER] Node {node} decayed and swept to cold storage.")
                
            self.db._save_graph()
            
        # Write to archive
        archive_file = ARCHIVE_DIR / f"cold_storage_{int(time.time())}.json"
        with open(archive_file, "w", encoding="utf-8") as f:
            json.dump(archive_payload, f, indent=2)
            
        # Compress into cold_storage_archive.zip
        zip_path = ARCHIVE_DIR / "cold_storage_archive.zip"
        with zipfile.ZipFile(zip_path, "a", zipfile.ZIP_DEFLATED) as archive:
            archive.write(archive_file, arcname=archive_file.name)
            
        # Delete the raw json after zipping
        archive_file.unlink()
        
        print("[LIFECYCLE MANAGER] Decay sweep complete. Archive updated.")
