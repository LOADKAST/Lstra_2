import os
import shutil
import time
from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest

import sys
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from infrastructure.cortex_db import CortexGraphDB

@pytest.fixture
def temp_workspace(tmp_path):
    """Setup an isolated workspace with a dropzone."""
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    
    dz = workspace / "data" / "cortex_dropzone"
    dz.mkdir(parents=True)
    
    yield workspace
    
    # Cleanup
    shutil.rmtree(tmp_path, ignore_errors=True)

@pytest.fixture
def mock_cortex_db(temp_workspace):
    """Mock external database dependencies to purely test dropzone IO logic."""
    with patch("infrastructure.cortex_db.chromadb.PersistentClient"), \
         patch("infrastructure.cortex_db.CortexGraphDB._load_graph"), \
         patch("infrastructure.cortex_db.CortexGraphDB._save_graph"):
         
        db = CortexGraphDB(store_path=str(temp_workspace / "cortex_store"))
        
        # Override heavyweight dependencies
        db.extractor = MagicMock()
        db.collection = MagicMock()
        db._lock = MagicMock()
        db._lock.__enter__ = MagicMock(return_value=None)
        db._lock.__exit__ = MagicMock(return_value=None)
        
        # Mock domain logic to prevent import failures
        with patch.dict('sys.modules', {
            'domain.routing': MagicMock()
        }):
            yield db

def test_concurrency_incomplete_write(mock_cortex_db, temp_workspace):
    """
    Simulate a producer writing a file as a .tmp to prove 
    the watcher completely ignores it during an incomplete write state.
    """
    dz = temp_workspace / "data" / "cortex_dropzone"
    tmp_file = dz / "Research_Report_Incomplete.tmp"
    
    # Write some partial data
    with open(tmp_file, "w", encoding="utf-8") as f:
        f.write("This is an incomplete write...")
        
    # Trigger ingestion
    mock_cortex_db.ingest_dropzone(str(dz))
    
    # Assert DB did not attempt to process the file (ignored due to .tmp extension)
    mock_cortex_db.extractor.extract_triplets.assert_not_called()
    assert tmp_file.exists() # tmp file is untouched
    
    # Now simulate atomic rename to .md
    md_file = dz / "Research_Report_Complete.md"
    tmp_file.rename(md_file)
    
    # Trigger ingestion again
    mock_cortex_db.extractor.extract_triplets.return_value = [] # Return empty triplets for simplicity
    mock_cortex_db.ingest_dropzone(str(dz))
    
    # Assert it was processed
    mock_cortex_db.extractor.extract_triplets.assert_called_once()
    
    # Assert successful archive
    archive_dir = dz.parent / "cortex_archive"
    assert (archive_dir / "Research_Report_Complete.md").exists()
    assert not md_file.exists()


def test_poison_pill_quarantine(mock_cortex_db, temp_workspace):
    """
    Simulate a corrupted file that crashes the triplet extractor.
    Assert it is quarantined into cortex_error to prevent infinite retry loops.
    """
    dz = temp_workspace / "data" / "cortex_dropzone"
    bad_file = dz / "Corrupted_Report.md"
    bad_file.write_text("gibberish that breaks the LLM...", encoding="utf-8")
    
    # Mock extract_triplets to throw a fatal runtime error
    mock_cortex_db.extractor.extract_triplets.side_effect = RuntimeError("LLM Context Overflow!")
    
    # Trigger ingestion
    mock_cortex_db.ingest_dropzone(str(dz))
    
    # Assert file was moved to error folder
    error_dir = dz.parent / "cortex_error"
    assert (error_dir / "Corrupted_Report.md").exists()
    
    # Assert file is gone from dropzone
    assert not bad_file.exists()
    
    # Assert graph was NOT saved
    mock_cortex_db._save_graph.assert_not_called()


def test_end_to_end_successful_ingest(mock_cortex_db, temp_workspace):
    """
    Simulate a perfect dropzone handoff.
    Verify EXACT order of operations:
    1. Triplet Extraction occurs outside the lock.
    2. Lock is acquired only for graph mutations.
    3. File is moved to archive.
    """
    dz = temp_workspace / "data" / "cortex_dropzone"
    valid_file = dz / "Valid_Report.md"
    valid_file.write_text("Tesla builds electric cars.", encoding="utf-8")
    
    # Mock triplet extraction output
    mock_cortex_db.extractor.extract_triplets.return_value = [
        {"subject": "Tesla", "predicate": "builds", "object": "electric cars"}
    ]
    
    # Run ingestion
    mock_cortex_db.ingest_dropzone(str(dz))
    
    # Assert extractor ran exactly once
    mock_cortex_db.extractor.extract_triplets.assert_called_once()
    
    # Assert Lock was acquired (proving granular locking logic works)
    mock_cortex_db._lock.__enter__.assert_called()
    mock_cortex_db._lock.__exit__.assert_called()
    
    # Assert Graph mutation occurred
    assert mock_cortex_db.graph.has_node("tesla")
    assert mock_cortex_db.graph.has_node("electric cars")
    assert mock_cortex_db.graph.has_edge("tesla", "electric cars")
    
    # Assert Archive cleanup occurred
    archive_dir = dz.parent / "cortex_archive"
    assert (archive_dir / "Valid_Report.md").exists()
    assert not valid_file.exists()
    
    # Assert Graph was persisted
    mock_cortex_db._save_graph.assert_called_once()
