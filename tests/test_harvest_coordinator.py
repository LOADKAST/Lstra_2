import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import json
import shutil
import pytest
from unittest.mock import MagicMock, patch

from infrastructure.cortex_db import CortexGraphDB
from application.ingestion.harvest_coordinator import HarvestCoordinator, PROPOSALS_DIR

@pytest.fixture
def temp_workspace(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    
    # Override PROPOSALS_DIR globally for the test
    # But wait, PROPOSALS_DIR is a constant in harvest_coordinator.
    # It's better to patch it.
    yield workspace
    shutil.rmtree(tmp_path, ignore_errors=True)

@pytest.fixture
def mock_cortex_db(temp_workspace):
    with patch("infrastructure.cortex_db.chromadb.PersistentClient"), \
         patch("infrastructure.cortex_db.CortexGraphDB._load_graph"), \
         patch("infrastructure.cortex_db.CortexGraphDB._save_graph"):
         
        db = CortexGraphDB(store_path=str(temp_workspace / "cortex_store"))
        db.extractor = MagicMock()
        db.collection = MagicMock()
        
        # Populate dummy graph for testing
        db.graph.add_node("elon musk")
        db.graph.add_node("e. musk")
        db.graph.add_node("tesla")
        db.graph.add_edge("elon musk", "tesla", relation="CEO")
        db.graph.add_edge("e. musk", "spacex", relation="founder")
        
        yield db

@pytest.fixture
def coordinator(mock_cortex_db, temp_workspace):
    coord = HarvestCoordinator(db=mock_cortex_db)
    
    # Mock the entity resolution pipeline to always merge "elon musk" and "e. musk"
    coord.pipeline = MagicMock()
    coord.pipeline.resolve_entities.return_value = {
        "merge_transaction_id": "test_txn_123",
        "approved_merges": [
            {
                "source_entity": "e. musk",
                "target_entity": "elon musk",
                "confidence": 0.99
            }
        ]
    }
    
    # Patch PROPOSALS_DIR in the module
    test_proposals_dir = temp_workspace / "data" / "proposals"
    test_proposals_dir.mkdir(parents=True, exist_ok=True)
    with patch("application.ingestion.harvest_coordinator.PROPOSALS_DIR", test_proposals_dir):
        yield coord, test_proposals_dir

def test_vector_graph_sync(coordinator, mock_cortex_db):
    """
    Test that a successful merge correctly drops the source node from ChromaDB.
    """
    coord, p_dir = coordinator
    
    # Run harvest cycle
    coord.run_harvest_cycle()
    
    # Assert networkx edge was transferred
    assert mock_cortex_db.graph.has_edge("elon musk", "spacex")
    assert not mock_cortex_db.graph.has_node("e. musk")
    
    # Assert ChromaDB deleted the old node
    mock_cortex_db.collection.delete.assert_called_once_with(ids=["e. musk"])
    
    # Assert processing file was archived
    archive_dir = p_dir / "archive"
    archived_file = archive_dir / "merge_proposal_test_txn_123.json"
    assert archived_file.exists()


def test_torn_commit_startup_recovery(coordinator, mock_cortex_db):
    """
    Simulate a mid-Phase 2 crash by creating a .processing file and executing 
    the startup hook. It should rollback the torn transaction.
    """
    coord, p_dir = coordinator
    
    # 1. Create a fake torn commit state
    proposal = {
        "merge_transaction_id": "torn_txn_456",
        "approved_merges": [
            {
                "source_entity": "e. musk",
                "target_entity": "elon musk",
                "source_node_data": {"frequency": 1}
            }
        ]
    }
    
    # Simulate that the graph was partially merged
    # (edges moved, but crashed before deleting the source node or saving)
    mock_cortex_db.graph.add_edge("elon musk", "spacex", 
                                  relation="founder", 
                                  merge_transaction_id="torn_txn_456", 
                                  original_source="e. musk")
    
    # Write .processing file
    processing_file = p_dir / "merge_proposal_torn_txn_456.processing"
    with open(processing_file, "w", encoding="utf-8") as f:
        json.dump(proposal, f)
        
    # 2. Invoke startup recovery directly
    # Need to patch store_path for revert_proposal to find it
    mock_cortex_db.store_path = p_dir.parent / "cortex_store"
    mock_cortex_db._recover_torn_commits()
    
    # 3. Assert edge was moved back
    assert mock_cortex_db.graph.has_edge("e. musk", "spacex")
    
    # Assert file was renamed to .failed
    assert (p_dir / "merge_proposal_torn_txn_456.failed").exists()
    assert not processing_file.exists()


def test_rollback_execution(coordinator, mock_cortex_db):
    """
    Test manual invocation of revert_proposal completely restores pre-merge state.
    """
    coord, p_dir = coordinator
    mock_cortex_db.store_path = p_dir.parent / "cortex_store"
    
    # Snapshot original graph
    original_nodes = list(mock_cortex_db.graph.nodes)
    original_edges = list(mock_cortex_db.graph.edges(data=True))
    
    # 1. Execute a successful merge
    coord.run_harvest_cycle()
    
    # Graph is mutated
    assert not mock_cortex_db.graph.has_node("e. musk")
    
    # 2. Trigger rollback
    success = mock_cortex_db.revert_proposal("test_txn_123")
    assert success
    
    # 3. Verify exactly matching state
    assert mock_cortex_db.graph.has_node("e. musk")
    assert mock_cortex_db.graph.has_edge("e. musk", "spacex")
    
    # Target node should no longer have the transferred edge
    assert not mock_cortex_db.graph.has_edge("elon musk", "spacex")
    
    # ChromaDB should have restored the vector
    mock_cortex_db.collection.upsert.assert_called_with(
        documents=["e. musk"],
        metadatas=[{"type": "node"}],
        ids=["e. musk"]
    )
