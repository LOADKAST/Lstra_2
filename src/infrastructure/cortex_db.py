import csv
import hashlib
import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Set

import chromadb
import docx
from infrastructure.llm_client import OpenAI, OpenAIError, get_local_llm_base_url

from routing_weights import (
    build_fallback_tags,
    load_source_tags,
    normalize_tags,
    save_source_tags,
    seed_weights_from_tags,
)


import os
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent.parent

# Reroute database storage into the /data/ directory
STORE_PATH = str(WORKSPACE_ROOT / "data" / "cortex_store")
MANIFEST_PATH = str(WORKSPACE_ROOT / "data" / "cortex_manifest.json")
SOURCE_TAGS_PATH = str(WORKSPACE_ROOT / "data" / "cortex_source_tags.json")

# The dropzone can remain in the root or be moved to /data/dropzone
DROPZONE_PATH = str(WORKSPACE_ROOT / "cortex_dropzone")

TAGGER_TIMEOUT_SECONDS = 12.0
TAGGER_MAX_RETRIES = 0
TAGGER_SAMPLE_CHARS = 2000
TAGGER_MAX_TAGS = 4


class CortexDB:
    """Advanced Local Vector Database with Context-Aware Chunking."""

    def __init__(self, store_path: str = STORE_PATH):
        self._lock = threading.Lock()
        self.store_path = Path(store_path)
        self.store_path.mkdir(parents=True, exist_ok=True)
        self.manifest_path = Path(MANIFEST_PATH)
        self.source_tags_path = Path(SOURCE_TAGS_PATH)
        # Initialize the local persistent vector database
        self.client = chromadb.PersistentClient(path=str(self.store_path))
        self._llm_base_url = get_local_llm_base_url()
        self._tagger_client = OpenAI(
            base_url=self._llm_base_url,
            api_key="sk-local-token",
            timeout=TAGGER_TIMEOUT_SECONDS,
            max_retries=TAGGER_MAX_RETRIES,
        )

        # Chroma automatically uses the 'all-MiniLM-L6-v2' embedding model
        # which is extremely fast and runs perfectly on an RTX A2000.
        self.collection = self.client.get_or_create_collection(name="workspace_knowledge")

    def _utc_now_iso(self) -> str:
        return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    def _generate_source_profile(self, filename: str, text_excerpt: str) -> Dict[str, Any]:
        """Generate concise summary/tags for a source using local LLM with fallback heuristics."""
        excerpt = text_excerpt.strip()[:TAGGER_SAMPLE_CHARS]
        fallback_tags = build_fallback_tags(filename, excerpt, max_tags=TAGGER_MAX_TAGS)
        fallback_summary = (
            excerpt[:300].strip()
            if excerpt
            else f"Indexed source file: {filename}."
        )

        if not excerpt:
            return {
                "summary": fallback_summary,
                "tags": fallback_tags,
            }

        system_prompt = (
            "You are a strict metadata extractor. Return ONLY JSON with keys: "
            "summary (string) and tags (array of exactly 4 concise multi-word topical phrases). "
            "Do not include command verbs like run, execute, search, code, script, python."
        )
        user_prompt = (
            f"Filename: {filename}\n"
            "Analyze this document excerpt and produce one concise summary and 4 topical tags.\n\n"
            f"Excerpt:\n{excerpt}"
        )

        try:
            response = self._tagger_client.chat.completions.create(
                model="local-model",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0,
                max_tokens=220,
                response_format={"type": "json_object"},
                timeout=TAGGER_TIMEOUT_SECONDS,
            )
            content = response.choices[0].message.content or "{}"
            payload = json.loads(content)
        except (OpenAIError, json.JSONDecodeError, TypeError, ValueError):
            payload = {}

        summary = str(payload.get("summary", "")).strip() if isinstance(payload, dict) else ""
        raw_tags = payload.get("tags", []) if isinstance(payload, dict) else []
        if not isinstance(raw_tags, list):
            raw_tags = []

        tags = normalize_tags(raw_tags, max_tags=TAGGER_MAX_TAGS)
        if not tags:
            tags = fallback_tags
        if not summary:
            summary = fallback_summary

        return {
            "summary": summary,
            "tags": tags,
        }

    def _compute_file_hash(self, filepath: Path) -> str:
        """Compute SHA-256 hash for a file in streaming mode (64KB chunks)."""
        digest = hashlib.sha256()
        with open(filepath, "rb") as f:
            while True:
                block = f.read(65536)
                if not block:
                    break
                digest.update(block)
        return digest.hexdigest()

    def get_manifest_snapshot(self) -> Dict[str, Dict[str, Any]]:
        """Public read-only manifest view for diagnostics and observability."""
        return self._load_manifest()

    def _load_manifest(self) -> Dict[str, Dict[str, Any]]:
        """Load manifest data using V2 structure and gracefully handle V1 format."""
        if not self.manifest_path.exists():
            return {}

        try:
            data = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            return {}

        if not isinstance(data, dict):
            return {}

        manifest: Dict[str, Dict[str, Any]] = {}
        for filename, entry in data.items():
            if not isinstance(filename, str):
                continue

            # V2 format
            if isinstance(entry, dict):
                try:
                    mtime = float(entry.get("mtime", 0.0))
                    size = int(entry.get("size", -1))
                    file_hash = str(entry.get("hash", "")).strip()
                except (TypeError, ValueError):
                    continue

                manifest[filename] = {
                    "mtime": mtime,
                    "size": size,
                    "hash": file_hash,
                }
                continue

            # Legacy V1 format (filename -> float timestamp)
            if isinstance(entry, (int, float)):
                manifest[filename] = {
                    "mtime": float(entry),
                    "size": -1,
                    "hash": "",
                }
                continue

        return manifest

    def _save_manifest(self, manifest_dict: Dict[str, Dict[str, Any]]) -> None:
        """Safely persist V2 manifest map to disk."""
        self.manifest_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = Path(f"{self.manifest_path}.tmp")

        sanitized_manifest: Dict[str, Dict[str, Any]] = {}
        for filename, entry in manifest_dict.items():
            if not isinstance(filename, str) or not isinstance(entry, dict):
                continue
            try:
                mtime = float(entry.get("mtime", 0.0))
                size = int(entry.get("size", -1))
                file_hash = str(entry.get("hash", "")).strip()
            except (TypeError, ValueError):
                continue

            sanitized_manifest[filename] = {
                "mtime": mtime,
                "size": size,
                "hash": file_hash,
            }

        try:
            payload = json.dumps(sanitized_manifest, ensure_ascii=False, indent=2, sort_keys=True)
            temp_path.write_text(payload, encoding="utf-8")
            os.replace(temp_path, self.manifest_path)
        except (OSError, TypeError, ValueError) as e:
            print(f"[CORTEX ERROR] Failed to save manifest: {e}")
            try:
                if temp_path.exists():
                    temp_path.unlink()
            except OSError:
                pass

    def _chunk_text(
        self,
        text: str,
        filename: str,
        chunk_size: int = 1200,
        overlap: int = 200,
    ) -> List[Dict[str, Any]]:
        """Smart chunking using a sliding window with overlap to drastically reduce embedding overhead."""
        chunks: List[Dict[str, Any]] = []

        # Normalize whitespace to prevent messy chunk boundaries.
        clean_text = " ".join(text.split())
        if not clean_text:
            return chunks

        # Guardrails to prevent non-advancing windows.
        if chunk_size <= 0:
            chunk_size = 1200
        if overlap < 0:
            overlap = 0
        if overlap >= chunk_size:
            overlap = max(0, chunk_size // 4)

        text_len = len(clean_text)
        start = 0

        while start < text_len:
            end = min(start + chunk_size, text_len)

            # If we aren't at the end of the file, backtrack to the nearest
            # boundary so we avoid slicing words awkwardly.
            if end < text_len:
                while end > start and clean_text[end - 1] not in [" ", ".", "!", "?", "\n"]:
                    end -= 1
                if end == start:  # Fallback for very long strings with no spaces.
                    end = min(start + chunk_size, text_len)

            chunk = clean_text[start:end].strip()

            if len(chunk) > 50:
                chunks.append({"text": chunk, "meta": {"filename": filename, "type": "text/plain"}})

            # Advance with overlap while ensuring forward progress.
            next_start = end - overlap
            if next_start <= start:
                next_start = end
            start = next_start

        return chunks

    def _chunk_csv(self, filepath: Path) -> List[Dict[str, Any]]:
        """Smart chunking for .csv: groups rows and attaches the header to every chunk."""
        chunks: List[Dict[str, Any]] = []
        try:
            with open(filepath, "r", encoding="utf-8-sig") as f:
                reader = csv.reader(f)
                rows = list(reader)
                if not rows:
                    return []

                headers = rows[0]
                data_rows = rows[1:]

                # Group every 5 rows into a chunk, keeping the header context
                for i in range(0, len(data_rows), 5):
                    chunk_rows = data_rows[i : i + 5]
                    chunk_text = f"CSV Header: {', '.join(headers)}\n"
                    for row in chunk_rows:
                        chunk_text += f"Row: {', '.join(row)}\n"
                    chunks.append({"text": chunk_text, "meta": {"filename": filepath.name, "type": "csv"}})
        except (OSError, UnicodeError, csv.Error, TypeError, ValueError) as e:
            print(f"[CORTEX ERROR] Failed to parse CSV {filepath.name}: {e}")
        return chunks

    def _chunk_docx(self, filepath: Path) -> List[Dict[str, Any]]:
        """Smart chunking for .docx by extracting paragraphs."""
        chunks: List[Dict[str, Any]] = []
        try:
            doc = docx.Document(filepath)
            for para in doc.paragraphs:
                if len(para.text.strip()) > 50:
                    chunks.append({"text": para.text.strip(), "meta": {"filename": filepath.name, "type": "docx"}})
        except (OSError, TypeError, ValueError) as e:
            print(f"[CORTEX ERROR] Failed to parse DOCX {filepath.name}: {e}")
        return chunks

    def _get_chroma_max_batch_size(self) -> int:
        """Read Chroma's runtime max batch size with a safe fallback."""
        fallback_max_batch_size = 5000
        try:
            if hasattr(self.client, "get_max_batch_size"):
                max_batch_size = int(self.client.get_max_batch_size())
                if max_batch_size > 0:
                    return max_batch_size
        except (TypeError, ValueError) as e:
            print(f"[CORTEX WARN] Could not read Chroma max batch size: {e}")
        return fallback_max_batch_size

    def absorb_directory(self, dir_path: str = "./cortex_dropzone"):
        """Scans the dropzone and indexes new documents into the Vector DB."""
        target_dir = Path(dir_path)
        target_dir.mkdir(parents=True, exist_ok=True)

        indexed_log: List[tuple[str, int]] = []
        skipped_log: List[str] = []
        failed_log: List[str] = []

        def _print_ingestion_report() -> None:
            print("\n=== CORTEX INGESTION REPORT ===")
            for filename, count in indexed_log:
                print(f"[INDEXED] {filename:<25} ({count} chunks)")
            for filename in skipped_log:
                print(f"[SKIPPED] {filename:<25} (Unchanged)")
            for filename in failed_log:
                print(f"[FAILED]  {filename:<25} (Error/Unsupported)")
            print("===============================\n")

        supported_suffixes = {".txt", ".md", ".csv", ".docx"}

        manifest = self._load_manifest()
        updated_manifest = dict(manifest)
        source_tags = load_source_tags(self.source_tags_path)
        source_tags_changed = False
        source_profiles_updated = 0
        pending_weight_seed_tags: List[str] = []

        print(f"\n[CORTEX] Scanning {target_dir.name} for unindexed knowledge...")

        # V2 ghost-pruning pass: remove vectors for files no longer present on disk.
        current_files = {filepath.name for filepath in target_dir.glob("*.*")}
        missing_files = sorted(set(updated_manifest.keys()) - current_files)
        with self._lock:
            for missing_file in missing_files:
                self.collection.delete(where={"filename": missing_file})
                updated_manifest.pop(missing_file, None)
                if source_tags.pop(missing_file, None) is not None:
                    source_tags_changed = True
        print(f"[CORTEX] Pruned {len(missing_files)} deleted files from the database.")

        all_chunks: List[Dict[str, Any]] = []
        all_chunk_ids: List[str] = []
        files_to_reindex: Set[str] = set()
        skipped_files = 0

        for filepath in sorted(target_dir.glob("*.*"), key=lambda p: p.name.lower()):
            print(f"[CORTEX] Analyzing {filepath.name}...")
            suffix = filepath.suffix.lower()
            if suffix not in supported_suffixes:
                print("   ↳ ❌ Failed (Format/Error)")
                failed_log.append(filepath.name)
                continue

            try:
                file_stat = os.stat(filepath)
                current_modified_ts = float(file_stat.st_mtime)
                current_size = int(file_stat.st_size)
            except OSError as e:
                print(f"[CORTEX ERROR] Failed to stat file {filepath.name}: {e}")
                print("   ↳ ❌ Failed (Format/Error)")
                failed_log.append(filepath.name)
                continue

            existing_entry = updated_manifest.get(filepath.name)
            stored_mtime = -1.0
            stored_size = -1
            stored_hash = ""
            if isinstance(existing_entry, dict):
                try:
                    stored_mtime = float(existing_entry.get("mtime", -1.0))
                    stored_size = int(existing_entry.get("size", -1))
                    stored_hash = str(existing_entry.get("hash", "")).strip()
                except (TypeError, ValueError):
                    stored_mtime = -1.0
                    stored_size = -1
                    stored_hash = ""

            # Fast dedupe check: unchanged metadata.
            if stored_hash and current_modified_ts == stored_mtime and current_size == stored_size:
                skipped_files += 1
                print("   ↳ ⏭️ Skipped (Unchanged)")
                skipped_log.append(filepath.name)
                continue

            try:
                current_hash = self._compute_file_hash(filepath)
            except OSError as e:
                print(f"[CORTEX ERROR] Failed to hash file {filepath.name}: {e}")
                print("   ↳ ❌ Failed (Format/Error)")
                failed_log.append(filepath.name)
                continue

            # Slow dedupe check: metadata changed, content hash unchanged.
            if stored_hash and current_hash == stored_hash:
                updated_manifest[filepath.name] = {
                    "mtime": current_modified_ts,
                    "size": current_size,
                    "hash": current_hash,
                }
                skipped_files += 1
                print("   ↳ ⏭️ Skipped (Unchanged)")
                skipped_log.append(filepath.name)
                continue

            # Existing file changed (or migrated from V1) -> prune old chunks before upsert.
            if existing_entry is not None:
                files_to_reindex.add(filepath.name)

            file_chunks: List[Dict[str, Any]]
            raw_text_for_profile = ""

            try:
                if suffix in [".txt", ".md"]:
                    text = filepath.read_text(encoding="utf-8", errors="ignore")
                    raw_text_for_profile = text
                    file_chunks = self._chunk_text(text, filepath.name)
                elif suffix == ".csv":
                    file_chunks = self._chunk_csv(filepath)
                else:
                    file_chunks = self._chunk_docx(filepath)
            except (OSError, TypeError, ValueError) as e:
                print(f"[CORTEX ERROR] Failed during chunking for {filepath.name}: {e}")
                print("   ↳ ❌ Failed (Format/Error)")
                failed_log.append(filepath.name)
                continue

            file_chunk_count = len(file_chunks)
            print(f"   ↳ ✅ Indexed ({file_chunk_count} chunks)")
            indexed_log.append((filepath.name, file_chunk_count))

            profile_excerpt = raw_text_for_profile.strip()[:TAGGER_SAMPLE_CHARS]
            if not profile_excerpt and file_chunks:
                profile_excerpt = " ".join(
                    str(chunk.get("text", "")) for chunk in file_chunks[:3]
                )[:TAGGER_SAMPLE_CHARS]

            profile = self._generate_source_profile(filepath.name, profile_excerpt)
            profile_tags = normalize_tags(profile.get("tags", []), max_tags=TAGGER_MAX_TAGS)
            source_tags[filepath.name] = {
                "hash": current_hash,
                "summary": str(profile.get("summary", "")).strip(),
                "tags": profile_tags,
                "processed_at": self._utc_now_iso(),
            }
            source_tags_changed = True
            source_profiles_updated += 1
            pending_weight_seed_tags.extend(profile_tags)

            all_chunks.extend(file_chunks)
            all_chunk_ids.extend(
                [
                    hashlib.sha256(f"{chunk['meta']['filename']}_chunk_{i}".encode()).hexdigest()
                    for i, chunk in enumerate(file_chunks)
                ]
            )

            updated_manifest[filepath.name] = {
                "mtime": current_modified_ts,
                "size": current_size,
                "hash": current_hash,
            }

        seeded_weight_entries = 0
        if pending_weight_seed_tags:
            seeded_weight_entries = seed_weights_from_tags(
                pending_weight_seed_tags,
                target_intent="query_cortex",
                initial_weight=0.75,
                evidence_count=1,
                source="auto_tagger",
            )

        if source_tags_changed:
            save_source_tags(source_tags, self.source_tags_path)

        print(f"[CORTEX] Skipping {skipped_files} previously absorbed files.")

        if not all_chunks and not files_to_reindex:
            if skipped_files > 0 or missing_files:
                print("[CORTEX] No new or modified files to absorb.")
            else:
                print("[CORTEX] Dropzone is empty or no valid files found.")

            if updated_manifest != manifest:
                self._save_manifest(updated_manifest)
            _print_ingestion_report()
            if source_profiles_updated > 0 or seeded_weight_entries > 0:
                print(
                    f"[WEIGHT MATRIX] Profiled {source_profiles_updated} file(s); "
                    f"seeded {seeded_weight_entries} new routing phrase weight(s)."
                )
            return

        with self._lock:
            for filename in sorted(files_to_reindex):
                self.collection.delete(where={"filename": filename})

            if all_chunks:
                documents = [c["text"] for c in all_chunks]
                metadatas = [c["meta"] for c in all_chunks]

                total_chunks = len(all_chunk_ids)
                max_batch_size = self._get_chroma_max_batch_size()
                total_batches = (total_chunks + max_batch_size - 1) // max_batch_size

                if total_batches > 1:
                    print(
                        f"[CORTEX] Upserting {total_chunks} chunks in {total_batches} batches "
                        f"(max batch size {max_batch_size})."
                    )

                for batch_index, start in enumerate(range(0, total_chunks, max_batch_size), start=1):
                    end = min(start + max_batch_size, total_chunks)
                    self.collection.upsert(
                        ids=all_chunk_ids[start:end],
                        documents=documents[start:end],
                        metadatas=metadatas[start:end],
                    )
                    if total_batches > 1:
                        print(
                            f"[CORTEX]   ↳ Upserted batch {batch_index}/{total_batches} "
                            f"({end - start} chunks)."
                        )

            self._save_manifest(updated_manifest)

        if all_chunks:
            print(f"[CORTEX] Successfully absorbed {len(all_chunks)} semantic chunks into Long-Term Memory.")
        else:
            print("[CORTEX] Updated index state with no new chunks to upsert.")

        _print_ingestion_report()
        if source_profiles_updated > 0 or seeded_weight_entries > 0:
            print(
                f"[WEIGHT MATRIX] Profiled {source_profiles_updated} file(s); "
                f"seeded {seeded_weight_entries} new routing phrase weight(s)."
            )

    def query_cortex(self, user_query: str, n_results: int = 3) -> str:
        """Searches the vector database for the closest mathematical matches to the query."""
        with self._lock:
            if self.collection.count() == 0:
                return "The Cortex is empty. No documents have been absorbed yet."

            results = self.collection.query(
                query_texts=[user_query],
                n_results=n_results,
            )

            if not results["documents"] or not results["documents"][0]:
                return "No relevant information found in the Cortex."

            docs = results["documents"][0]
            metas = results["metadatas"][0]

            formatted_output = "--- CORTEX RETRIEVAL RESULTS ---\n"
            for doc, meta in zip(docs, metas):
                filename = meta.get("filename", "Unknown Source")
                formatted_output += f"\n[Source: {filename}]\n{doc}\n"

            return formatted_output
