import hashlib
import json
import os
from pathlib import Path
from datetime import datetime, timezone

def get_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(8192):
            h.update(chunk)
    return h.hexdigest()

def register():
    workspace = Path(__file__).resolve().parent
    skills_dir = workspace / "skills_library"
    manifest_path = workspace / "data" / "skills_manifest.json"
    
    if not manifest_path.exists():
        manifest = {}
    else:
        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest = json.load(f)
            
    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    
    descriptions = {
        "game_loop": "Core game loop manager for quiz and fill-in-the-blank games.",
        "gen_blank": "Generates a fill-in-the-blank game round based on input sentence.",
        "gen_quiz": "Generates a quiz game round on a specified topic.",
        "live_news": "Fetches recent news headlines.",
        "live_stocks": "Fetches simulated or live stock market information.",
        "logic_verifier": "Verifies logical consistency of statements.",
        "pattern_predictor": "Predicts sequences or patterns.",
        "personality_engine": "Manages game host personalities and dynamic responses.",
        "perspective_analyzer": "Analyzes a topic from multiple perspectives.",
        "read_page": "Reads raw content from a local file or webpage.",
        "research_agent": "Conducts research steps over local data.",
        "task_manager": "Manages lists of user tasks (add, complete, list).",
        "word_freq_counter": "Counts word frequencies in a target text file.",
        "workflow_runner": "Runs complex multi-step automation workflows."
    }
    
    for py_file in skills_dir.glob("*.py"):
        name = py_file.stem
        if name.startswith("__"):
            continue
        
        file_hash = get_sha256(py_file)
        desc = descriptions.get(name, f"Local library skill: {name}")
        
        if name not in manifest:
            manifest[name] = {
                "created_at": now,
                "description": desc,
                "failure_count": 0,
                "filename": py_file.name,
                "hash": file_hash,
                "last_error": "",
                "last_updated": now,
                "success_count": 0
            }
            print(f"Registered new skill: {name}")
        else:
            # Update hash if changed
            if manifest[name]["hash"] != file_hash:
                manifest[name]["hash"] = file_hash
                manifest[name]["last_updated"] = now
                print(f"Updated hash for skill: {name}")
                
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, sort_keys=True, ensure_ascii=False)
    print("Skills manifest updated successfully!")

if __name__ == "__main__":
    register()
