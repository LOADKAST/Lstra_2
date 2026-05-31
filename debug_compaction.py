import sys
import json
import ast
from src.domain.memory import MemoryManager
from src.infrastructure.llm_client import client

def run_debug():
    mm = MemoryManager()
    entries = mm._load_ledger()
    target_keywords = ['iterative', '100 iterations', 'execution plan', 'loop guard']
    clustered_indices = []
    for i, entry in enumerate(entries):
        relations = entry.get('relations', [])
        if isinstance(relations, list):
            for rel in relations:
                if isinstance(rel, dict):
                    obj_text = str(rel.get('object', '')).lower()
                    if any(kw in obj_text for kw in target_keywords):
                        clustered_indices.append(i)
                        break

    clustered_entries = [entries[i] for i in clustered_indices]
    simplified_payload = []
    for e in clustered_entries:
        simplified_payload.append({
            "summary": e.get("summary", ""),
            "relations": e.get("relations", [])
        })

    payload = json.dumps(simplified_payload, ensure_ascii=False)

    system_prompt = (
        "You are a core memory architect for an AI agent. Review the following redundant memory entries. "
        "Consolidate them into a single, comprehensive memory object. Return ONLY valid JSON with the keys: "
        "'summary' (string), 'key_facts' (array of strings), and 'relations' (array of objects with 'subject', "
        "'predicate', 'object'). Discard redundant variations and provide a single authoritative rule. "
        "DO NOT output markdown formatting like ```json, just output the raw JSON object."
    )

    response = client.chat.completions.create(
        model='local-model',
        messages=[
            {'role': 'system', 'content': system_prompt},
            {'role': 'user', 'content': payload + "\n\n```json\n{"}
        ],
        temperature=0.3,
        max_tokens=2000
    )
    content = response.choices[0].message.content or ''
    print('--- RAW CONTENT ---')
    print(content)
    print('--- END RAW CONTENT ---')

if __name__ == "__main__":
    run_debug()
