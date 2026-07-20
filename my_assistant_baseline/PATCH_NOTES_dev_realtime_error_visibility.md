3.9.2-dev-realtime hotfix

What this patch fixes
- Makes /dev/realtime surface backend websocket errors clearly instead of leaving the page looking unresponsive.
- Replaces raw JSON/base64 log spam with summarized log lines for send/recv events.
- Adds a browser-side JS error hook so front-end script failures show up in the log panel.
- Adds regression tests for summarized logging and for websocket text turns that fail because Ollama is unreachable.

What this patch does not fix
- It does not start Ollama for you.
- If the backend still reports `Failed to reach Ollama at http://localhost:11434/api`, you still need to start Ollama and ensure the target model is available.
