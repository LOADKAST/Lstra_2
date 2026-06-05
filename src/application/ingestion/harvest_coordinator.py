import time
import json
import asyncio
from pathlib import Path

# --- VECTOR 3 NEW IMPORTS ---
from infrastructure.cognitive_lock import acquire_llm_lock, release_llm_lock
from engines.web_engine import WebEngine
from infrastructure.llm_client import client, OPENAI_TIMEOUT_SECONDS
# ----------------------------

from infrastructure.cortex_db import CortexGraphDB
from application.ingestion.entity_resolution import EntityResolutionPipeline

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent.parent
PROPOSALS_DIR = WORKSPACE_ROOT / "data" / "proposals"
DROPZONE_DIR = WORKSPACE_ROOT / "data" / "cortex_dropzone"

class HarvestCoordinator:
    """
    Asynchronous rolling interval manager for the Pre-Ingestion Pipeline.
    Runs every 4 hours.
    """
    def __init__(self, db: CortexGraphDB):
        self.db = db
        self.pipeline = EntityResolutionPipeline()
        self.web_engine = WebEngine()
        PROPOSALS_DIR.mkdir(parents=True, exist_ok=True)
        DROPZONE_DIR.mkdir(parents=True, exist_ok=True)

    def _identify_fringe_nodes(self) -> list[str]:
        """The Curiosity Heuristic: Finds shallow nodes attached to deep core nodes."""
        fringe_targets = []
        with self.db._lock:
            for node in self.db.graph.nodes:
                if self.db.graph.degree(node) == 1:
                    # Check its only neighbor to see if it's a "Core Node"
                    neighbor = list(self.db.graph.neighbors(node))[0]
                    if self.db.graph.degree(neighbor) > 3:
                        fringe_targets.append(node)
        
        # Limit to 2 per cycle to prevent API rate limiting and LLM burnout
        return fringe_targets[:2]

    def _epistemological_filter(self, web_text: str, anchor_node: str) -> list[dict]:
        """The Zero-Trust Firewall: Strips noise, hallucination, and marketing."""
        system_prompt = (
            "You are Astra's Epistemological Filter. Your job is to extract factual "
            "Subject-Predicate-Object triplets from the provided web text.\n"
            "CRITICAL RULES:\n"
            "1. ONLY extract information corroborated as objective fact.\n"
            "2. STRIP all marketing copy, adjectives, and opinions.\n"
            f"3. Every triplet MUST logically connect back to the anchor concept: '{anchor_node}'.\n"
            "4. Return ONLY a JSON object with a 'triplets' array.\n\n"
            "SCHEMA:\n"
            "{\"triplets\": [{\"subject\": \"...\", \"predicate\": \"...\", \"object\": \"...\"}]}"
        )
        
        try:
            # We must acquire the LLM lock before invoking inference
            acquire_llm_lock(blocking=True)
            response = client.chat.completions.create(
                model="local-model",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": f"Web Text:\n{web_text}"}
                ],
                temperature=0.0, # Zero temperature for strict factual extraction
                max_tokens=1000,
                response_format={"type": "json_object"},
                timeout=OPENAI_TIMEOUT_SECONDS,
            )
            content = response.choices[0].message.content or "{}"
            payload = json.loads(content)
            return payload.get("triplets", [])
        except Exception as e:
            print(f"[HARVEST FILTER ERROR] {e}")
            return []
        finally:
            release_llm_lock()

    def _run_curiosity_exploration(self):
        """Executes the silent fetch, filters the data, and drops it into quarantine."""
        print("[HARVEST COORDINATOR] Initiating Curiosity-Driven Web Exploration...")
        targets = self._identify_fringe_nodes()
        
        if not targets:
            print("[HARVEST COORDINATOR] No fringe nodes found. Graph is dense.")
            return

        for target in targets:
            print(f"[HARVEST COORDINATOR] Investigating fringe concept: '{target}'...")
            
            # 1. The Silent Fetch
            web_results = self.web_engine.perform_web_search(f"What is {target} definition facts", max_results=2)
            if "NO_GROUNDED_RESULTS" in web_results:
                continue
                
            # 2. The Epistemological Filter
            triplets = self._epistemological_filter(web_results, target)
            if not triplets:
                continue
                
            # 3. Assimilation via Dropzone Quarantine
            content = f"# Autonomous Harvest: {target}\n\n*Gathered by Astra Harvester*\n\n"
            for t in triplets:
                content += f"- {t.get('subject', 'Unknown')} **{t.get('predicate', 'is')}** {t.get('object', 'Unknown')}\n"
                
            safe_target = "".join(c if c.isalnum() else "_" for c in target)
            file_name = f"Curiosity_Harvest_{safe_target}_{int(time.time())}.txt"
            file_path = DROPZONE_DIR / file_name
            
            # Write atomically to dropzone
            import os
            temp_path = file_path.with_suffix(".tmp")
            temp_path.write_text(content, encoding="utf-8")
            os.replace(temp_path, file_path)
            
            print(f"[HARVEST COORDINATOR] 🌾 Successfully harvested {len(triplets)} verified facts about '{target}'. Dropped into Cortex.")

    def run_harvest_cycle(self):
        print("[HARVEST COORDINATOR] Starting 4-hour entity resolution cycle...")
        
        # 1. Harvest nodes
        with self.db._lock:
            all_nodes = list(self.db.graph.nodes)
        
        # In a real scenario, we'd fetch newly ingested nodes (from an episodic ledger)
        # For demonstration, we simulate 'new_entities' as the last 50 nodes
        if len(all_nodes) < 2:
            print("[HARVEST COORDINATOR] Not enough nodes for resolution.")
            return

        active_nodes = all_nodes
        new_entities = all_nodes[-50:]

        if not new_entities:
            return

        # 2. Resolve entities
        proposal = self.pipeline.resolve_entities(active_nodes, new_entities)
        proposal["timestamp"] = int(time.time())
        
        # 3. Two-Phase Commit: Save dry-run proposal (.pending)
        proposal_file_pending = PROPOSALS_DIR / f"merge_proposal_{proposal['merge_transaction_id']}.pending"
        with open(proposal_file_pending, "w", encoding="utf-8") as f:
            json.dump(proposal, f, indent=2)
            
        print(f"[HARVEST COORDINATOR] Proposal {proposal['merge_transaction_id']} generated.")

        # HITL Quarantine Isolation
        if proposal.get("held_for_review"):
            quar_dir = PROPOSALS_DIR / "quarantine"
            quar_dir.mkdir(exist_ok=True)
            quar_file = quar_dir / f"review_{proposal['merge_transaction_id']}.json"
            with open(quar_file, "w", encoding="utf-8") as f:
                json.dump(proposal["held_for_review"], f, indent=2)
            print(f"[HARVEST HITL] {len(proposal['held_for_review'])} merges quarantined for review.")

        # 4. Apply approved merges
        if proposal["approved_merges"]:
            # State Transition: pending -> processing
            proposal_file_processing = PROPOSALS_DIR / f"merge_proposal_{proposal['merge_transaction_id']}.processing"
            
            import os
            if os.name == 'nt' and proposal_file_processing.exists():
                os.replace(proposal_file_pending, proposal_file_processing)
            else:
                proposal_file_pending.rename(proposal_file_processing)
            
            # Enrich proposal with node backups for rollback
            with self.db._lock:
                for merge in proposal["approved_merges"]:
                    src = merge["source_entity"]
                    if self.db.graph.has_node(src):
                        merge["source_node_data"] = dict(self.db.graph.nodes[src])
            
            # Re-save processing file with backup data
            with open(proposal_file_processing, "w", encoding="utf-8") as f:
                json.dump(proposal, f, indent=2)

            for merge in proposal["approved_merges"]:
                src = merge["source_entity"]
                target = merge["target_entity"]
                
                with self.db._lock:
                    if self.db.graph.has_node(src) and self.db.graph.has_node(target):
                        # Merge edges
                        for u, v, data in list(self.db.graph.edges(src, data=True)):
                            self.db.graph.add_edge(target, v, **data)
                            self.db.graph.edges[target, v]["merge_transaction_id"] = proposal["merge_transaction_id"]
                            self.db.graph.edges[target, v]["original_source"] = src
                            
                        for u, v, data in list(self.db.graph.in_edges(src, data=True)):
                            self.db.graph.add_edge(u, target, **data)
                            self.db.graph.edges[u, target]["merge_transaction_id"] = proposal["merge_transaction_id"]
                            self.db.graph.edges[u, target]["original_source"] = src
                            
                        # Drop old node
                        self.db.graph.remove_node(src)
                        
                # Purge ChromaDB orphaned vector (outside lock!)
                try:
                    self.db.collection.delete(ids=[src])
                except Exception as e:
                    print(f"[HARVEST COORDINATOR] ChromaDB delete warning for {src}: {e}")
                    
                print(f"[HARVEST COORDINATOR] Merged {src} -> {target}")
            
            with self.db._lock:
                self.db._save_graph()
            
            print("[HARVEST COORDINATOR] Merge commit applied to graph.")
            
            # State Transition: processing -> archive
            archive_dir = PROPOSALS_DIR / "archive"
            archive_dir.mkdir(exist_ok=True)
            archived_file = archive_dir / f"merge_proposal_{proposal['merge_transaction_id']}.json"
            if os.name == 'nt' and archived_file.exists():
                os.replace(proposal_file_processing, archived_file)
            else:
                proposal_file_processing.rename(archived_file)
            
        # 5. TTL Cleanup (30 days)
        archive_dir = PROPOSALS_DIR / "archive"
        if archive_dir.exists():
            now = time.time()
            for f in archive_dir.glob("*.json"):
                if now - f.stat().st_mtime > 30 * 86400:
                    f.unlink()

        # --- VECTOR 3 PATCH: Curiosity Exploration Hook ---
        try:
            self._run_curiosity_exploration()
        except Exception as e:
            print(f"[HARVEST COORDINATOR] Curiosity exploration failed: {e}")
        # --------------------------------------------------

    async def start_daemon(self, interval_hours: int = 4):
        """Rolling background loop"""
        interval_seconds = interval_hours * 3600
        while True:
            await asyncio.sleep(interval_seconds)
            try:
                self.run_harvest_cycle()
            except Exception as e:
                print(f"[HARVEST ERROR] {e}")
