import os
# Configure global thread count for ONNX runtime to prevent CPU core/thread thrashing on Windows
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"
os.environ["OPENBLAS_NUM_THREADS"] = "1"

import json
import re
import threading
from pathlib import Path
from typing import Dict, Any, List, Optional, Set, Tuple

import networkx as nx
import chromadb
import hashlib
import shutil
import time
from infrastructure.cortex_extractor import CortexExtractor

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent
STORE_PATH = str(WORKSPACE_ROOT / "data" / "cortex_store")
GRAPH_PATH = str(WORKSPACE_ROOT / "data" / "cortex_graph.json")
MANIFEST_PATH = str(WORKSPACE_ROOT / "data" / "cortex_manifest.json")
SOURCE_TAGS_PATH = str(WORKSPACE_ROOT / "data" / "cortex_source_tags.json")
DEFAULT_DROPZONE_PATH = str(WORKSPACE_ROOT / "cortex_dropzone")

class CortexGraphDB:
    """Memory 2.0: Real-time Hybrid Knowledge Graph Store."""

    _QUERY_STOPWORDS: Set[str] = {
        "about",
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "do",
        "for",
        "from",
        "have",
        "i",
        "in",
        "is",
        "it",
        "know",
        "like",
        "me",
        "more",
        "my",
        "of",
        "on",
        "or",
        "please",
        "the",
        "tell",
        "to",
        "what",
        "which",
        "who",
        "you",
        "your",
    }

    _CATALOG_MARKERS: Set[str] = {
        "book",
        "books",
        "title",
        "titles",
        "library",
        "archive",
        "list",
        "sources",
        "documents",
        "files",
    }

    _CATALOG_GENERIC_TERMS: Set[str] = {
        "book",
        "books",
        "title",
        "titles",
        "library",
        "archive",
        "list",
        "source",
        "sources",
        "document",
        "documents",
        "file",
        "files",
    }

    _DETAIL_MARKERS: Set[str] = {
        "tell me more",
        "more about",
        "details",
        "detail",
        "explain",
        "summary",
        "summarize",
    }
    
    def __init__(self, store_path: str = STORE_PATH, graph_path: str = GRAPH_PATH):
        self._lock = threading.RLock()
        self.store_path = Path(store_path)
        self.store_path.mkdir(parents=True, exist_ok=True)
        self.graph_path = Path(graph_path)
        self.manifest_path = self.store_path.parent / "cortex_manifest.json"
        self.source_tags_path = self.store_path.parent / "cortex_source_tags.json"
        
        # Load or initialize the NetworkX Graph
        self.graph = nx.DiGraph()
        self._load_graph()
        
        # Initialize the persistent ChromaDB for fast node lookup
        # --- PHASE 1 PATCH: Graceful Degraded Boot ---
        try:
            self.client = chromadb.PersistentClient(path=str(self.store_path))
            self.collection = self.client.get_or_create_collection(
                name="workspace_knowledge",
                metadata={
                    "embedding_model": "all-MiniLM-L6-v2",
                    "embedding_dimension": 384,
                    "embedding_source": "chroma-default-onnx"
                }
            )
            # Prewarm the embedding function
            self.collection.query(query_texts=["prewarm"], n_results=1)
        except Exception as e:
            print(f"[CORTEX SYSTEM CRITICAL] ChromaDB initialization failed. Falling back to Graph-Only mode. Error: {e}")
            self.collection = None
            
        self.extractor = CortexExtractor()
        
        # --- PHASE 2 PATCH: Quarantine Registry ---
        self._quarantine_registry: Dict[str, int] = {}
        
        # Check for Torn Commits (Mid-Phase 2 crashes)
        self._recover_torn_commits()

    def _load_graph(self):
        with self._lock:
            if self.graph_path.exists():
                try:
                    data = json.loads(self.graph_path.read_text(encoding="utf-8"))
                    self.graph = nx.node_link_graph(data)
                except Exception as e:
                    print(f"[CORTEX] Failed to load graph: {e}")

    def _save_graph(self):
        # We assume self._lock is held by the caller
        graph_copy = self.graph.copy()
        threading.Thread(target=self._async_write, args=(graph_copy,), daemon=True).start()

    def _async_write(self, graph_copy):
        import uuid
        self.graph_path.parent.mkdir(parents=True, exist_ok=True)
        data = nx.node_link_data(graph_copy)
        
        # --- PHASE 1 PATCH: Thread-Safe Atomic Writes ---
        unique_id = uuid.uuid4().hex
        temp_path = self.graph_path.parent / f"{self.graph_path.stem}_{unique_id}.tmp"
        
        temp_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        temp_path.replace(self.graph_path) # Atomic OS-level replace

    def _recover_torn_commits(self):
        proposal_dir = self.store_path.parent / "proposals"
        if not proposal_dir.exists():
            return
            
        torn_files = list(proposal_dir.glob("*.processing"))
        for f in torn_files:
            import re
            m = re.match(r"merge_proposal_(.+)\.processing", f.name)
            if m:
                proposal_id = m.group(1)
                print(f"[CORTEX SYSTEM] Found torn commit {proposal_id}. Initiating automated rollback...")
                success = self.revert_proposal(proposal_id)
                if success:
                    f.rename(f.with_suffix('.failed'))
                    print(f"[CORTEX SYSTEM] Torn commit {proposal_id} safely rolled back and quarantined.")

    def revert_proposal(self, proposal_id: str):
        """Deterministically undo a merge using the transaction ledger."""
        proposal_dir = self.store_path.parent / "proposals"
        
        target_file = None
        for p in proposal_dir.rglob(f"merge_proposal_{proposal_id}.*"):
            if p.is_file() and p.suffix in [".processing", ".json"]:
                target_file = p
                break
                
        if not target_file:
            print(f"[CORTEX] Rollback failed: Could not find ledger for {proposal_id}")
            return False
            
        import json
        try:
            with open(target_file, "r", encoding="utf-8") as f:
                proposal = json.load(f)
        except Exception as e:
            print(f"[CORTEX] Rollback failed: Unreadable ledger - {e}")
            return False
            
        with self._lock:
            for merge in proposal.get("approved_merges", []):
                src = merge.get("source_entity")
                target = merge.get("target_entity")
                src_data = merge.get("source_node_data", {})
                if not src or not target:
                    continue
                
                # 1. Recreate the source node if missing
                if not self.graph.has_node(src):
                    self.graph.add_node(src, **src_data)
                    
                # 2. Detach edges from target and attach to src
                edges_to_remove = []
                edges_to_add = []
                
                # Out-edges
                for u, v, data in list(self.graph.edges(target, data=True)):
                    if data.get("merge_transaction_id") == proposal_id and data.get("original_source") == src:
                        edges_to_remove.append((u, v))
                        edges_to_add.append((src, v, data))
                        
                # In-edges
                for u, v, data in list(self.graph.in_edges(target, data=True)):
                    if data.get("merge_transaction_id") == proposal_id and data.get("original_source") == src:
                        edges_to_remove.append((u, v))
                        edges_to_add.append((u, src, data))
                        
                # Apply edge mutations
                for u, v in edges_to_remove:
                    if self.graph.has_edge(u, v):
                        self.graph.remove_edge(u, v)
                        
                for u, v, data in edges_to_add:
                    data_clean = dict(data)
                    data_clean.pop("merge_transaction_id", None)
                    data_clean.pop("original_source", None)
                    self.graph.add_edge(u, v, **data_clean)
                    
                print(f"[CORTEX] Rolled back merge: {target} -> {src}")
            
            self._save_graph()
            
        # Re-upsert source node to ChromaDB
        for merge in proposal.get("approved_merges", []):
            src = merge.get("source_entity")
            if src:
                try:
                    if self.collection:
                        self.collection.upsert(
                            documents=[src],
                            metadatas=[{"type": "node"}],
                            ids=[src]
                        )
                except Exception as e:
                    print(f"[CORTEX] ChromaDB rollback warning for {src}: {e}")
                
        print(f"[CORTEX] Rollback of {proposal_id} completed successfully.")
        return True

    def _load_manifest(self) -> Dict[str, Any]:
        with self._lock:
            if not self.manifest_path.exists():
                return {}
            try:
                payload = json.loads(self.manifest_path.read_text(encoding="utf-8"))
                return payload if isinstance(payload, dict) else {}
            except (OSError, json.JSONDecodeError, TypeError):
                return {}

    def _save_manifest(self, manifest: Dict[str, Any]):
        with self._lock:
            self.manifest_path.parent.mkdir(parents=True, exist_ok=True)
            self.manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    def get_manifest_snapshot(self) -> Dict[str, Any]:
        return self._load_manifest()

    def absorb_directory(self, dropzone_path: Optional[str] = None):
        self.ingest_dropzone(dropzone_path or DEFAULT_DROPZONE_PATH)

    def _load_source_tags(self) -> Dict[str, Any]:
        with self._lock:
            if not self.source_tags_path.exists():
                return {}
            try:
                payload = json.loads(self.source_tags_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError, TypeError):
                return {}
            return payload if isinstance(payload, dict) else {}

    def _extract_query_terms(self, query: str) -> List[str]:
        tokens = re.findall(r"[a-z0-9']+", query.lower())
        terms: List[str] = []
        seen: Set[str] = set()

        for token in tokens:
            normalized = token.strip("'")
            if normalized.endswith("s") and len(normalized) > 4:
                normalized = normalized[:-1]
            if len(normalized) < 3 or normalized in self._QUERY_STOPWORDS:
                continue
            if normalized in seen:
                continue
            seen.add(normalized)
            terms.append(normalized)

        return terms

    def _looks_like_catalog_request(self, lowered_query: str) -> bool:
        if any(marker in lowered_query for marker in self._CATALOG_MARKERS):
            return True
        return "what do you have" in lowered_query or "have on" in lowered_query

    def _extract_title_hint(self, lowered_query: str) -> Optional[str]:
        quoted_matches = re.findall(r'"([^"]{4,})"|\'([^\']{4,})\'', lowered_query)
        for pair in quoted_matches:
            for candidate in pair:
                cleaned = re.sub(r"\s+", " ", candidate).strip(" ?!.,;:")
                if cleaned.endswith(".txt") or cleaned.endswith(".md"):
                    cleaned = cleaned[:-4]
                if len(cleaned.split()) >= 2:
                    return cleaned

        pattern = re.compile(
            r"(?:more about|about|on|regarding|for|read)\s+([a-z0-9][a-z0-9\s'\-]{3,})",
            flags=re.IGNORECASE,
        )
        match = pattern.search(lowered_query)
        if not match:
            return None

        cleaned = re.sub(r"\s+", " ", match.group(1)).strip(" ?!.,;:")
        if cleaned.endswith(".txt") or cleaned.endswith(".md"):
            cleaned = cleaned[:-4]
        if len(cleaned.split()) < 2:
            return None
        return cleaned

    def _looks_like_detail_request(self, lowered_query: str) -> bool:
        return any(marker in lowered_query for marker in self._DETAIL_MARKERS)

    def _truncate_summary(self, summary: str, max_chars: int = 360) -> str:
        compact = re.sub(r"\s+", " ", summary).strip()
        if len(compact) <= max_chars:
            return compact
        return compact[: max_chars - 3].rstrip() + "..."

    def _build_catalog_reply(
        self,
        query: str,
        *,
        require_catalog_intent: bool,
        max_results: int = 8,
    ) -> Optional[str]:
        source_tags = self._load_source_tags()
        if not source_tags:
            return None

        lowered_query = query.lower()
        if require_catalog_intent and not self._looks_like_catalog_request(lowered_query):
            return None

        title_hint = self._extract_title_hint(lowered_query)
        is_detail_request = self._looks_like_detail_request(lowered_query)

        query_terms = self._extract_query_terms(query)
        if not query_terms:
            return None

        focus_terms = [
            term for term in query_terms if term not in self._CATALOG_GENERIC_TERMS
        ]

        candidates: List[Tuple[int, str, List[str], str, bool]] = []
        for filename, metadata in source_tags.items():
            if not isinstance(filename, str) or not filename:
                continue

            tags: List[str] = []
            summary = ""
            if isinstance(metadata, dict):
                raw_tags = metadata.get("tags", [])
                if isinstance(raw_tags, list):
                    tags = [str(tag) for tag in raw_tags]
                summary = str(metadata.get("summary", ""))

            filename_base = Path(filename).stem.lower()
            tags_l = [tag.lower() for tag in tags]
            tags_blob = " ".join(tags_l)
            summary_l = summary.lower()[:2000]

            matched_terms: List[str] = []
            score = 0
            matched_focus_in_index = False
            has_title_hint_match = False

            if title_hint and (title_hint in filename_base or title_hint in tags_blob):
                score += 25
                has_title_hint_match = True

            for term in query_terms:
                in_filename = term in filename_base
                in_tags = term in tags_blob
                in_summary = term in summary_l

                if not (in_filename or in_tags or in_summary):
                    continue

                matched_terms.append(term)

                if in_filename:
                    score += 6
                    if term in focus_terms:
                        matched_focus_in_index = True
                    continue

                if in_tags:
                    score += 4
                    if term in focus_terms:
                        matched_focus_in_index = True
                    continue

                # Summary-only hits are weak evidence and should not dominate ranking.
                score += 1

            if focus_terms and not (matched_focus_in_index or has_title_hint_match):
                continue

            if score > 0:
                candidates.append(
                    (score, filename, sorted(set(matched_terms)), summary, has_title_hint_match)
                )

        if not candidates:
            return None

        candidates.sort(key=lambda item: (-item[0], item[1].lower()))

        top_score, top_filename, _, top_summary, top_is_title_match = candidates[0]
        if (is_detail_request or title_hint is not None) and (top_is_title_match or top_score >= 12):
            lines = [f"Top local match: {top_filename}"]
            
            file_content = ""
            workspace_root = self.store_path.parent.parent
            for dropzone in [workspace_root / "cortex_dropzone", workspace_root / "data" / "cortex_dropzone", workspace_root]:
                potential_paths = list(dropzone.rglob(top_filename))
                if potential_paths:
                    try:
                        file_content = potential_paths[0].read_text(encoding="utf-8", errors="ignore")
                        break
                    except Exception:
                        pass
                        
            if file_content:
                lines.append(f"\n--- FILE CONTENT ({top_filename}) ---")
                lines.append(file_content[:4000] + ("...\n[Content truncated]" if len(file_content) > 4000 else ""))
                lines.append("-----------------------------------")
            elif top_summary.strip():
                lines.append(f"Summary excerpt: {self._truncate_summary(top_summary)}")

            related = [item for item in candidates[1:] if item[0] >= max(4, top_score // 3)]
            if related:
                lines.append("\nRelated local sources:")
                for idx, (_, filename, matched_terms, _, _) in enumerate(related[:3], start=1):
                    if matched_terms:
                        lines.append(f"{idx}. {filename} (matched: {', '.join(matched_terms[:3])})")
                    else:
                        lines.append(f"{idx}. {filename}")
            return "\n".join(lines)

        lines = ["Matched local sources from your Cortex library:"]
        for idx, (_, filename, matched_terms, _, _) in enumerate(candidates[:max_results], start=1):
            if matched_terms:
                lines.append(
                    f"{idx}. {filename} (matched: {', '.join(matched_terms[:4])})"
                )
            else:
                lines.append(f"{idx}. {filename}")

        return "\n".join(lines)

    def _normalize_entity(self, entity: str) -> str:
        """Strict/Fuzzy normalization for rapid ingestion without LLM overhead."""
        return entity.strip().lower()

    def ingest_dropzone(self, dropzone_path: str):
        dz = Path(dropzone_path)
        if not dz.exists():
            return
            
        archive_dir = dz.parent / "cortex_archive"
        error_dir = dz.parent / "cortex_error"
        archive_dir.mkdir(parents=True, exist_ok=True)
        error_dir.mkdir(parents=True, exist_ok=True)
            
        new_triplets = False
        
        provenance_path = dz.parent / "cortex_provenance.json"
        provenance = {}
        if provenance_path.exists():
            try:
                provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
            except Exception:
                pass
        
        for file_path in dz.rglob("*"):
            if file_path.is_file() and file_path.suffix.lower() in [".txt", ".md"]:
                filename = file_path.name
                file_str = str(file_path)

                # --- PHASE 2 PATCH: Check Quarantine Status ---
                if self._quarantine_registry.get(file_str, 0) >= 3:
                    try:
                        # Rename the file so the watcher stops seeing it as .txt/.md
                        file_path.rename(file_path.with_suffix('.quarantined'))
                        print(f"[CORTEX SYSTEM] File {filename} permanently quarantined due to recursive OS locks.")
                    except OSError:
                        pass
                    continue
                
                # Ingestion is now silent to prevent CLI spam during heavy backlogs
                try:
                    # Check if file is locked before reading
                    try:
                        with open(file_path, "a+"):
                            pass
                        text = file_path.read_text(encoding="utf-8", errors="ignore")
                        
                        file_hash = hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()
                        
                        if file_hash in provenance:
                            print(f"[CORTEX] File {filename} already ingested (Provenance Match). Archiving directly.")
                            try:
                                shutil.move(str(file_path), str(archive_dir / filename))
                            except OSError:
                                self._quarantine_registry[file_str] = self._quarantine_registry.get(file_str, 0) + 1
                            continue
                    except OSError:
                        print(f"[CORTEX] File {filename} is locked (likely still writing). Skipping for this cycle.")
                        continue

                    chunks = self.extractor.chunk_text(text)
                    
                    for chunk_idx, chunk_text in enumerate(chunks):
                        # Triplet extraction (No lock, prevents freezing the main thread)
                        triplets = []
                        max_retries = 3
                        base_backoff = 10
                        for attempt in range(max_retries):
                            try:
                                from infrastructure.cognitive_lock import acquire_llm_lock, release_llm_lock
                                acquire_llm_lock(blocking=True)
                                try:
                                    triplets = self.extractor.extract_triplets(chunk_text)
                                finally:
                                    release_llm_lock()
                                break
                            except Exception as extract_err:
                                if "time" in str(extract_err).lower() and "out" in str(extract_err).lower() and attempt < max_retries - 1:
                                    print(f"[CORTEX EXTRACTOR] LLM busy/loading. Backing off for {base_backoff}s...")
                                    time.sleep(base_backoff)
                                    base_backoff *= 2
                                else:
                                    raise extract_err
                        
                        # Graph Mutation (Locked)
                        with self._lock:
                            # Upsert the raw text chunk into ChromaDB
                            chunk_id = f"{filename}_chunk_{chunk_idx}"
                            try:
                                if self.collection:
                                    self.collection.upsert(
                                        documents=[chunk_text],
                                        metadatas=[{"type": "chunk", "filename": filename, "chunk_idx": chunk_idx}],
                                        ids=[chunk_id]
                                    )
                            except Exception as e:
                                print(f"[CORTEX] ChromaDB upsert failed for chunk {chunk_id}: {e}")

                            for t in triplets:
                                subj = self._normalize_entity(t["subject"])
                                pred = self._normalize_entity(t["predicate"])
                                obj = self._normalize_entity(t["object"])
                                
                                if not subj or not obj:
                                    continue
                                
                                current_time = int(time.time())
                                
                                # Add to NetworkX (Nodes)
                                for node, orig in [(subj, t["subject"]), (obj, t["object"])]:
                                    if self.graph.has_node(node):
                                        freq = self.graph.nodes[node].get("frequency", 0) + 1
                                        self.graph.nodes[node]["frequency"] = freq
                                        self.graph.nodes[node]["recency"] = current_time
                                    else:
                                        self.graph.add_node(
                                            node, 
                                            original=orig, 
                                            frequency=1, 
                                            recency=current_time, 
                                            importance_flag=0
                                        )
                                
                                # Add to NetworkX (Edges)
                                if self.graph.has_edge(subj, obj):
                                    freq = self.graph.edges[subj, obj].get("frequency", 0) + 1
                                    self.graph.edges[subj, obj]["frequency"] = freq
                                    self.graph.edges[subj, obj]["recency"] = current_time
                                else:
                                    self.graph.add_edge(
                                        subj, 
                                        obj, 
                                        relation=pred, 
                                        frequency=1, 
                                        recency=current_time, 
                                        importance_flag=0
                                    )
                                
                                # Add subjects to ChromaDB for fast entry-point retrieval
                                try:
                                    if self.collection:
                                        self.collection.upsert(
                                            documents=[t["subject"]],
                                            metadatas=[{"type": "node"}],
                                            ids=[subj]
                                        )
                                except Exception as e:
                                    print(f"[CORTEX] ChromaDB upsert failed for node {subj}: {e}")
                                
                    # Tag extraction and weight seeding (Phase 1 Auto-Tagger)
                    try:
                        from domain.routing import (
                            build_fallback_tags,
                            upsert_source_tag_entry,
                            seed_weights_from_tags,
                        )
                        
                        # Generate candidate tags from the first 1500 chars
                        tags = build_fallback_tags(filename, text[:1500], max_tags=4)
                        
                        # Generate file content hash
                        file_hash = hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()
                        
                        # Save to cortex_source_tags.json
                        upsert_source_tag_entry(
                            filename=filename,
                            file_hash=file_hash,
                            summary=text[:200].strip(),
                            tags=tags,
                            source_tags_path=self.source_tags_path
                        )
                        
                        # Seed weights registry
                        seed_weights_from_tags(
                            tags=tags,
                            target_intent="query_cortex",
                            initial_weight=0.75,
                            evidence_count=1,
                            source="auto_tagger"
                        )
                    except Exception as tag_err:
                        print(f"[CORTEX] Auto-tagger warning for {filename}: {tag_err}")
                        
                    # Successful ingestion: Archive the file and update provenance
                    provenance[file_hash] = int(time.time())
                    provenance_path.write_text(json.dumps(provenance), encoding="utf-8")
                    
                    try:
                        shutil.move(str(file_path), str(archive_dir / filename))
                    except OSError:
                        self._quarantine_registry[file_str] = self._quarantine_registry.get(file_str, 0) + 1
                    new_triplets = True
                except Exception as e:
                    print(f"[CORTEX] Failed to process {filename}: {e}")
                    # Quarantine to avoid infinite retry loop
                    try:
                        shutil.move(str(file_path), str(error_dir / filename))
                    except OSError:
                        self._quarantine_registry[file_str] = self._quarantine_registry.get(file_str, 0) + 1
            
        if new_triplets:
            with self._lock:
                self._save_graph()
            print("[CORTEX] Knowledge Graph updated and persisted.")

    def query_cortex(self, query: str) -> str:
        """Legacy method for semantic search, adapted for Graph DB."""
        catalog_reply = self._build_catalog_reply(query, require_catalog_intent=True)
        if catalog_reply:
            return catalog_reply

        # --- ASTRA 4.0 PATCH: Dropzone Fallback for Massive Unindexed Files ---
        query_terms = set(self._extract_query_terms(query))
        if query_terms:
            workspace_root = self.store_path.parent.parent
            for dz in [workspace_root / "cortex_dropzone", workspace_root / "data" / "cortex_dropzone"]:
                if dz.exists():
                    for p in dz.rglob("*"):
                        if p.is_file() and p.suffix.lower() in [".txt", ".md"]:
                            matched = sum(1 for t in query_terms if t in p.name.lower())
                            if matched >= max(1, len(query_terms) // 2):
                                try:
                                    content = p.read_text(encoding="utf-8", errors="ignore")
                                    return f"--- UNINDEXED LOCAL FILE CONTENT ({p.name}) ---\n{content[:5000]}...\n[Content truncated]"
                                except Exception:
                                    pass

        if self.graph.number_of_nodes() == 0:
            catalog_fallback = self._build_catalog_reply(query, require_catalog_intent=False)
            if catalog_fallback:
                return catalog_fallback
            return "Cortex Graph is empty."
            
        # 1. Use ChromaDB to find the closest node subject to the natural language query
        try:
            if self.collection:
                results = self.collection.query(
                    query_texts=[query],
                    n_results=5
                )
            else:
                results = {}
        except Exception:
            return "Graph search failed."

        result_ids = results.get("ids") if isinstance(results, dict) else None
        result_docs = results.get("documents") if isinstance(results, dict) else None
        result_metas = results.get("metadatas") if isinstance(results, dict) else None
        
        if not result_ids or not result_ids[0]:
            catalog_fallback = self._build_catalog_reply(query, require_catalog_intent=False)
            if catalog_fallback:
                return catalog_fallback
            return "No relevant graph nodes or text chunks found."

        found_items = zip(
            result_ids[0], 
            result_docs[0] if result_docs and result_docs[0] else [None]*len(result_ids[0]), 
            result_metas[0] if result_metas and result_metas[0] else [{}]*len(result_ids[0])
        )
        output = []
        
        # 2. Walk the graph from these nodes, and stitch raw chunks
        for item_id, doc, meta in found_items:
            item_type = meta.get("type", "node") if meta else "node"
            
            if item_type == "chunk" and doc:
                filename = meta.get("filename", "unknown_source")
                output.append(f"--- Raw Text Excerpt ({filename}) ---")
                output.append(doc)
                output.append("-" * 40)
            elif item_type == "node":
                if self.graph.has_node(item_id):
                    orig = self.graph.nodes[item_id].get("original", item_id)
                    output.append(f"Entity: {orig}")
                    
                    edges = list(self.graph.edges(item_id, data=True))
                    visited = {item_id}
                    
                    if edges:
                        for u, v, data in edges:
                            visited.add(v)
                            v_orig = self.graph.nodes[v].get("original", v)
                            rel = data.get("relation", "related_to")
                            output.append(f"  - {rel} -> {v_orig}")
                            
                            # Spreading Activation (2nd Degree)
                            second_edges = list(self.graph.edges(v, data=True))
                            for su, sv, sdata in second_edges:
                                if sv not in visited:
                                    visited.add(sv)
                                    sv_orig = self.graph.nodes[sv].get("original", sv)
                                    srel = sdata.get("relation", "related_to")
                                    output.append(f"      * {srel} -> {sv_orig}")
                        
        if not output:
            catalog_fallback = self._build_catalog_reply(query, require_catalog_intent=False)
            if catalog_fallback:
                return catalog_fallback
            return "Nodes found, but no relationships exist."
            
        return "\n".join(output)

    def compact_cortex(self, retention_days: int = 100):
        """Asynchronous offline task for deep LLM-based Entity Resolution & Synaptic Pruning."""
        from datetime import datetime, timezone

        print(f"[CORTEX] Initiating Synaptic Pruning (Retention: {retention_days} days)...")
        
        edges_to_remove = []
        with self._lock:
            # 1. Prune stale edges
            for u, v, data in list(self.graph.edges(data=True)):
                recency = data.get("recency")
                if not recency:
                    continue
                try:
                    if isinstance(recency, (int, float)):
                        edge_time = datetime.fromtimestamp(recency, tz=timezone.utc)
                    elif isinstance(recency, str) and recency.isdigit():
                        edge_time = datetime.fromtimestamp(float(recency), tz=timezone.utc)
                    else:
                        if isinstance(recency, str) and recency.endswith('Z'):
                            recency = recency[:-1] + '+00:00'
                        edge_time = datetime.fromisoformat(str(recency))
                        if edge_time.tzinfo is None:
                            edge_time = edge_time.replace(tzinfo=timezone.utc)
                            
                    now = datetime.now(timezone.utc)
                    delta = now - edge_time
                    if delta.days > retention_days:
                        edges_to_remove.append((u, v))
                except Exception:
                    pass

            for u, v in edges_to_remove:
                self.graph.remove_edge(u, v)
                
            # 2. Prune orphan nodes (degree == 0)
            nodes_to_remove = [n for n, d in self.graph.degree() if d == 0]
            for n in nodes_to_remove:
                self.graph.remove_node(n)
                try:
                    if self.collection:
                        self.collection.delete(ids=[n])
                except Exception:
                    pass
                    
            if edges_to_remove or nodes_to_remove:
                self._save_graph()
                print(f"[CORTEX] Pruned {len(edges_to_remove)} stale edges and {len(nodes_to_remove)} orphan nodes.")
            else:
                print("[CORTEX] Cortex is compact. No pruning needed.")

    def _get_nearest_node(self, text: str) -> str:
        """Query ChromaDB for the single closest node ID matching the text."""
        try:
            if not self.collection:
                return ""
            results = self.collection.query(
                query_texts=[text],
                n_results=10
            )
            result_ids = results.get("ids", [[]])[0]
            result_metas = results.get("metadatas", [[]])[0]
            
            for item_id, meta in zip(result_ids, result_metas):
                if meta and meta.get("type", "node") == "node":
                    return item_id
            return ""
        except Exception as e:
            return ""

    def find_logical_path(self, concept_a: str, concept_b: str) -> str:
        """Trace shortest path between two semantic concepts via network graph."""
        if self.graph.number_of_nodes() == 0:
            return "Cortex Graph is empty."
            
        id_a = self._get_nearest_node(concept_a)
        id_b = self._get_nearest_node(concept_b)
        
        if not id_a or not id_b:
            return f"Could not locate anchored semantic nodes for one or both concepts: '{concept_a}', '{concept_b}'."
            
        import networkx as nx
        try:
            path = nx.shortest_path(self.graph, source=id_a, target=id_b)
            
            output = [f"Semantic Path Found: {concept_a} -> {concept_b}"]
            for i in range(len(path) - 1):
                u = path[i]
                v = path[i+1]
                # NetworkX edge data retrieval
                edge_data = self.graph.get_edge_data(u, v, default={})
                if isinstance(edge_data, dict) and 0 in edge_data:
                    edge_data = edge_data[0]
                
                rel = edge_data.get("relation", "related_to")
                
                u_orig = self.graph.nodes[u].get("original", u)
                v_orig = self.graph.nodes[v].get("original", v)
                
                output.append(f"  [{u_orig}] --({rel})--> [{v_orig}]")
                
            return "\n".join(output)
        except nx.NetworkXNoPath:
            return f"No direct logical link found between '{concept_a}' and '{concept_b}'."
        except nx.NodeNotFound as e:
             return f"Pathfinding failed: {e}"

    def export_d3_json(self) -> str:
        """
        [STAFF ENGINEER AUDIT: PHASE 2 - ACID COMPLIANCE]
        Thread-safe JSON export of the entire NetworkX topology for the D3.js Visualizer.
        """
        with self._lock:
            nodes = []
            for n, attr in self.graph.nodes(data=True):
                # Scale weight: normalize degree centrality to a usable pixel range
                degree = self.graph.degree(n)
                weight = 5 + (degree * 4)
                
                # Semantic Grouping: fallback to 1 if no community is assigned
                group = attr.get("community", 1)
                
                nodes.append({
                    "id": n,
                    "group": group,
                    "weight": weight,
                    "degree": degree,
                    "metadata": attr
                })
                
            links = []
            for u, v, attr in self.graph.edges(data=True):
                links.append({
                    "source": u,
                    "target": v,
                    "predicate": attr.get("predicate", "related_to"),
                    "value": attr.get("weight", 1.0)
                })
                
            payload = {
                "nodes": nodes,
                "links": links
            }
            return json.dumps(payload, indent=2)
