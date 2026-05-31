from pathlib import Path
import re
from collections import Counter

def run(args):
    path = str(args.get("path", "")).strip()
    top_n = int(args.get("top_n", 10))
    if not path:
        return {"ok": False, "error": "path is required"}

    target = Path(path)
    if not target.exists() or not target.is_file():
        return {"ok": False, "error": f"file not found: {path}"}

    text = target.read_text(encoding="utf-8", errors="ignore")
    words = re.findall(r"[A-Za-z0-9']+", text.lower())
    counts = Counter(words)
    top_n = max(1, top_n)
    top_words = counts.most_common(top_n)

    return {
        "ok": True,
        "path": str(target),
        "total_words": len(words),
        "unique_words": len(counts),
        "top_words": top_words,
    }
