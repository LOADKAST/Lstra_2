@echo off
echo Starting local llama.cpp server with Qwen 3.5 9B GGUF...
.\tools\llama.cpp\llama-server.exe -m Models\Qwen3.5-9B-GGUF\Qwen3.5-9B-Q4_K_M.gguf --mmproj Models\Qwen3.5-9B-GGUF\mmproj-Qwen3.5-9B-BF16.gguf -ngl 99 -c 8192 --port 8080 --host 127.0.0.1
pause
