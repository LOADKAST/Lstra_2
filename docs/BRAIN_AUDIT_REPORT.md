# Brain Subsystem Audit Report (Memory, Ingestion, Embeddings, Retrieval, Compaction, Orchestration)

## Scope

This audit was run against the current workspace state at `c:\Users\deon0\Astra_2` with read-only diagnostics plus controlled runtime probes. Focus areas:

- Memory + episodic ledger
- Ingestion + manifest/source-tag integrity
- Embedding/vector store health
- Retrieval fidelity + latency
- Compaction recency/effectiveness
- Cognitive orchestration/routing safety

Machine-readable findings are provided in `findings.json`.

## Reproducibility Context

- OS: Windows 11 Pro (10.0.26200), 64-bit
- CPU: 12th Gen Intel(R) Core(TM) i9-12900 (16C/24T)
- RAM: 68,311,306,240 bytes
- Python: 3.13.2
- ChromaDB: 1.5.9
- Vector collection: `workspace_knowledge`

## Artifact Gate (Required vs Available)

### Available

- `data/cortex_manifest.json`
- `data/cortex_source_tags.json`
- `data/episodic_ledger.json`
- `data/routing_events.jsonl`
- `data/routing_weights.json`
- `data/cortex_store/chroma.sqlite3`

### Missing / Not Explicitly Versioned (Blocks strict acceptance)

1. Gold retrieval benchmark set for precision@5 (`query -> expected ids/files`)
2. Explicit embedding model/version provenance artifact (collection metadata is `null`)
3. Compaction before/after benchmark artifact (token reduction + recall preservation)
4. Freshness SLA declaration (streaming `<5m` vs batch `<24h`) and enforcement policy

### Extraction/bootstrap commands for missing artifacts (optional)

```text
# create retrieval gold-set scaffold
python -c "from pathlib import Path; Path('data/retrieval_goldset.json').write_text('{\"cases\": []}\n', encoding='utf-8')"

# capture embedding provenance snapshot scaffold
python -c "from pathlib import Path; Path('data/embedding_spec.json').write_text('{\"model\":\"unknown\",\"dimension\":384,\"source\":\"chroma-default\"}\n', encoding='utf-8')"

# create compaction benchmark scaffold
python -c "from pathlib import Path; Path('data/compaction_benchmark.json').write_text('{\"runs\": []}\n', encoding='utf-8')"
```

## Quantitative Results

### Core metrics output

```json
{
  "files": {
    "manifest_entries": 30,
    "source_tags_entries": 30,
    "duplicate_hash_groups": 1,
    "duplicated_files": 2
  },
  "ingestion": {
    "lag_count": 30,
    "lag_median_seconds": 1190779.929834,
    "lag_max_seconds": 1366056.538316
  },
  "compaction": {
    "dream_entries": 2,
    "last_dream_timestamp": "2026-05-31T16:56:07.444513Z"
  },
  "vector": {
    "collection": "workspace_knowledge",
    "vector_count": 29003,
    "expected_chunk_count": 29003,
    "index_count_delta_percent": 0.0,
    "embedding_dimensions_seen": [384],
    "embedding_nan_values": 0,
    "embedding_norm_min": 0.9999999961663893,
    "embedding_norm_median": 0.9999999997687513,
    "embedding_norm_max": 1.0000000051033746,
    "retrieval_latency_median_ms": 164.61800003889948,
    "retrieval_latency_p95_ms": 181.4982999349013,
    "proxy_hit_at_5": 0.84,
    "proxy_queries": 25
  },
  "routing_state_divergence": {
    "data_weights_entries": 122,
    "root_weights_entries": 4
  }
}
```

### Additional latency benchmark (warmed, n=100)

```json
{
  "samples": 100,
  "latency_median_ms": 197.69760000053793,
  "latency_p95_ms": 239.62550004944205,
  "latency_min_ms": 173.6502000130713,
  "latency_max_ms": 284.61329999845475
}
```

### Retrieval fidelity proxy over 30 tagged probes

```json
{
  "probe_count": 30,
  "hit_at_5": 0.8,
  "miss_count": 6
}
```

### Ingestion coverage and integrity snapshot

```json
{
  "drop_files": 30,
  "manifest_files": 30,
  "tag_files": 30,
  "missing_in_manifest": [],
  "missing_in_tags": [],
  "orphan_manifest": [],
  "orphan_tags": [],
  "small_or_zero_sized_manifest_entries": [
    ["Spanish for Dummies Audio Set.txt", 3],
    ["Testsss.txt", 0],
    ["The Complete Gods and Goddesses of Ancient Egypt.txt", 3]
  ]
}
```

### Chunk duplicate/corruption scan

```json
{
  "vector_count": 29003,
  "unique_document_texts": 29003,
  "duplicate_document_instances": 0,
  "duplicate_document_rate_percent": 0.0,
  "empty_chunks": 0,
  "short_chunks_lt_20_chars": 0
}
```

### Routing telemetry health

```json
{
  "events_total": 417,
  "selected_final_mismatch_count": 0,
  "correction_detected_count": 25,
  "success_detected_count": 50,
  "query_final_ambiguity_count": 39,
  "unique_queries": 78
}
```

### Security probe evidence (sandbox escape)

Probe result using `skill_factory._execute_skill_code` and importer restoration pattern:

```json
{
  "breach": true,
  "sample": [
    " Volume in drive C is Windows",
    " Directory of C:\\Users\\deon0\\Astra_2\\sandbox"
  ]
}
```

## Acceptance Threshold Evaluation

| Check                                |                     Target |                                Observed | Status                          |
| ------------------------------------ | -------------------------: | --------------------------------------: | ------------------------------- |
| Vector count vs expected chunk count |                        ±1% |             0.0% delta (29003 vs 29003) | ✅ Pass                          |
| Embedding dimension consistency      |         fixed expected dim |                  all sampled dims = 384 | ✅ Pass (sampled)                |
| Embedding NaN incidence              |                          0 |                                       0 | ✅ Pass (sampled)                |
| Retrieval precision@5                |                      >0.80 |                0.80 (proxy hit@5, n=30) | ⚠️ Borderline / artifact-missing |
| Retrieval median latency             |                     <50 ms |                       197.70 ms (n=100) | ❌ Fail                          |
| Freshness lag (streaming)            |                      <300s |                    median 1,190,779.93s | ❌ Fail vs streaming             |
| Freshness lag (batch)                |                   <86,400s |                       max 1,366,056.54s | ❌ Fail vs daily batch           |
| Compaction recency                   |   within configured window |       last dream `2026-05-31T16:56:07Z` | ✅ Pass (recency only)           |
| Compaction effectiveness + recall    | reduction with >90% recall | not measurable from available artifacts | ⛔ Blocked                       |
| Duplicate/corrupt chunks             |                      <0.5% |        0.0% exact dupes, 0 empty chunks | ✅ Pass                          |

## Key Root-Cause Findings (high impact)

1. **Sandbox escape vulnerability** in `skill_factory.py` (`_original_import` restoration path).
2. **UI runtime break** in `app.py` due undefined `user_msg` variable.
3. **Intent drop bug** in `intent_router.py` where `execute_dag` is produced but not accepted in final allowlist.
4. **Retrieval SLO miss** (median ~198ms) despite healthy index cardinality.
5. **State/model governance gaps** (missing explicit embedding provenance + missing gold benchmark artifacts).

## Additional Consistency Risks

- Routing logic duplicated across `routing_weights.py` and `src/domain/routing.py` with divergent decay semantics.
- Default source-tag paths in routing modules do not match the active source-tag file (`data/cortex_source_tags.json`).
- DAG template contract mismatch (`word_freq_counter` expects a file path, template supplies concatenated output text).

## Test Evidence

- Focused tests:
  - `pytest -q test_dag_router.py test_sandbox.py test_raw_stream.py` → **1 passed in 9.87s**
- Full test suite:
  - `pytest -q` did not complete within session window and was terminated (no additional output after command start).

## Recommended Remediation Order

1. **P0 Security:** patch sandbox escape path and add bypass regression tests.
2. **P0 Stability:** fix `app.py` undefined variable and `execute_dag` allowlist gap.
3. **P1 Performance:** optimize retrieval path to meet <50ms median target.
4. **P1 Governance:** add explicit embedding/model provenance + retrieval gold set + compaction benchmark artifacts.
5. **P2 Hygiene:** unify routing module implementation and canonical path constants.
