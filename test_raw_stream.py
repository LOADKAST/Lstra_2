import requests
import json
import time

print("Testing raw streaming API to llama-server...")
url = "http://127.0.0.1:8080/v1/chat/completions"
data = {
    "model": "local-model",
    "messages": [{"role": "user", "content": "Explain quantum computing."}],
    "stream": True,
    "max_tokens": 50
}

start = time.time()
with requests.post(url, json=data, stream=True) as r:
    for line in r.iter_lines():
        if line:
            decoded_line = line.decode('utf-8')
            print(f"[{time.time() - start:.2f}s] {decoded_line}")
