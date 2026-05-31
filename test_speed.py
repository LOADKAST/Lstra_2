import time
import sys
import os

# Add src to path so we can import application
sys.path.append(os.path.join(os.getcwd(), 'src'))
from application.intent_router import chat_with_bot

print("=== INFERENCE SPEED BENCHMARK ===")
print("Prompt: Explain quantum computing in one sentence.")
print("-" * 50)

start = time.time()
stream = chat_with_bot("Explain quantum computing in one sentence.", vibe="technical")

first_token_time = None
tokens = 0

print("Response: ", end="", flush=True)
for chunk in stream:
    if first_token_time is None and chunk.strip() != "":
        first_token_time = time.time()
    print(chunk, end="", flush=True)
    tokens += 1

end = time.time()
print("\n" + "-" * 50)

if first_token_time is None:
    first_token_time = end

ttft = first_token_time - start
total_time = end - start
tps = tokens / (end - first_token_time) if end > first_token_time else 0

print(f"Time to First Token (TTFT)  : {ttft:.3f} seconds")
print(f"Total Generation Time       : {total_time:.3f} seconds")
print(f"Total Chunks Received       : {tokens}")
print(f"Generation Speed            : {tps:.2f} chunks/sec")
print("=================================")
