from pathlib import Path
import re
from collections import Counter

def run(args):
    path = str(args.get("path", "")).strip()
    text = str(args.get("text", "")).strip()
    top_n = int(args.get("top_n", 10))
    
    if not path and not text:
        return {"ok": False, "error": "either 'path' or 'text' is required"}

    # Dynamic fallback: if path does not point to an existing file, treat the path string itself as raw text
    is_raw_text = False
    if path:
        target = Path(path)
        if target.exists() and target.is_file():
            text = target.read_text(encoding="utf-8", errors="ignore")
        else:
            text = path
            is_raw_text = True

    words = re.findall(r"[A-Za-z0-9']+", text.lower())
    counts = Counter(words)
    top_n = max(1, top_n)
    top_words = counts.most_common(top_n)

    return {
        "ok": True,
        "path": "raw_text_payload" if is_raw_text else path,
        "total_words": len(words),
        "unique_words": len(counts),
        "top_words": top_words,
    }
