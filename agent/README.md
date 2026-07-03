# Agent (Phase 3)

The reasoning loop that connects an LLM to the MCP servers.

## Design

- **Model adapter interface** — pluggable backends, all free:
  - Ollama (local, default): llama3.1:8b or qwen2.5:14b
  - Groq free tier (fast Llama 70B)
  - Gemini Flash free tier
- **Loop** — hand-rolled first (~150 lines): model picks tool -> MCP call ->
  result appended -> repeat until final report. Swap in LangGraph later if useful.
- **Guardrails** — read tools are free; write tools (PRs) require explicit
  human approval. Every tool call is logged to an append-only audit file.
- **Trigger** — cron/watcher polls the OSV feed; new advisory matching any
  package in the graph wakes the agent.

## Key principle

Deterministic retrieval, LLM reasoning on top. The graph answers "who is
affected" exactly; the LLM judges severity in context and writes the
human-readable impact report. This is why a free 8B model is enough.
