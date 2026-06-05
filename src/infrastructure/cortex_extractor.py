import json
from typing import List, Dict, Any
from infrastructure.llm_client import OpenAI, OpenAIError, get_local_llm_base_url

class CortexExtractor:
    def __init__(self, timeout: float = 180.0):
        self._llm_base_url = get_local_llm_base_url()
        self._client = OpenAI(
            base_url=self._llm_base_url,
            api_key="sk-local-token",
            timeout=timeout,
        )

    def chunk_text(self, text: str, chunk_size: int = 4000, overlap: int = 500) -> List[str]:
        """
        Splits a large text block into overlapping chunks to prevent VRAM overflow
        while maintaining semantic context across boundaries.
        """
        if not text:
            return []
            
        chunks = []
        start = 0
        text_length = len(text)
        
        while start < text_length:
            end = min(start + chunk_size, text_length)
            
            # If we're not at the end of the text, try to find a natural break point
            if end < text_length:
                # Look for the last newline or period within the overlap window
                search_window = text[end - overlap:end]
                last_newline = search_window.rfind('\n')
                last_period = search_window.rfind('.')
                
                if last_newline != -1:
                    end = end - overlap + last_newline + 1
                elif last_period != -1:
                    end = end - overlap + last_period + 1
                    
            chunks.append(text[start:end].strip())
            start = end - overlap if end < text_length else end
            
        return [c for c in chunks if c]

    def extract_triplets(self, text: str) -> List[Dict[str, str]]:
        """
        Uses local LLM to extract entity-relationship triplets.
        Returns a list of dicts with 'subject', 'predicate', 'object'.
        """
        if not text.strip():
            return []

        system_prompt = (
            "You are a strict knowledge graph extraction engine. "
            "Analyze the text and extract logical relationships in the form of triplets: Subject, Predicate, Object. "
            "Return ONLY a JSON object with the key 'triplets' containing an array of these objects. "
            "Example: {\"triplets\": [{\"subject\": \"Solid-state battery\", \"predicate\": \"increases\", \"object\": \"EV range\"}]}"
        )
        user_prompt = f"Extract triplets from this text:\n\n{text}"
        
        import time
        max_retries = 5
        retry_delay = 5.0
        
        for attempt in range(max_retries):
            try:
                response = self._client.chat.completions.create(
                    model="local-model",
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    temperature=0.1,
                    response_format={"type": "json_object"}
                )
                content = response.choices[0].message.content or "{}"
                payload = json.loads(content)
                triplets = payload.get("triplets", [])
                
                # Basic validation
                valid_triplets = []
                for t in triplets:
                    if isinstance(t, dict) and "subject" in t and "predicate" in t and "object" in t:
                        valid_triplets.append({
                            "subject": str(t["subject"]).strip(),
                            "predicate": str(t["predicate"]).strip(),
                            "object": str(t["object"]).strip(),
                        })
                return valid_triplets
            except Exception as e:
                error_str = str(e)
                # If the local inference server throws 503 because the model is loading into VRAM, we wait and retry.
                if "503" in error_str or "unavailable" in error_str.lower() or "loading model" in error_str.lower():
                    if attempt < max_retries - 1:
                        print(f"[CORTEX EXTRACTOR] Local model is loading into VRAM. Retrying in {retry_delay}s... ({attempt + 1}/{max_retries})")
                        time.sleep(retry_delay)
                        continue
                if "time" in error_str.lower() and "out" in error_str.lower():
                    raise e
                # Silently return empty list on failure to prevent CLI spam
                return []
        
        return []
