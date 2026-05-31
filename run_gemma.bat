@echo off
echo Starting local llama.cpp server with Gemma 3 4B IT GGUF...
.\tools\llama.cpp\llama-server.exe -m Models\gemma-3-4b-it-GGUF\gemma-3-4b-it-Q4_K_M.gguf --mmproj Models\gemma-3-4b-it-GGUF\mmproj-model-f16.gguf -ngl 99 -c 8192 --port 8080 --host 127.0.0.1
pause
