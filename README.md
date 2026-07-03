# Periscope

**Agentic supply-chain threat intelligence over a knowledge graph.**

Dependabot tells you what to bump. Periscope tells you what's actually at risk, why,
and answers your questions in plain English — from any MCP client, including Claude.

## The problem

When a serious vulnerability drops (log4j, xz-utils), every team asks the same three
questions: *are we affected, where exactly, and what do we change?* Answering that
manually takes days because the vulnerable package is usually buried deep in the
transitive dependency tree — and no free tool can answer cross-repo questions like:

- "Which of my repos are affected by CVE-2026-XXXX, and through what chain?"
- "What single upgrade clears the most criticals?"
- "Which packages in my tree have a single maintainer and no release in 2 years?"

## How it works

```
                        ┌─────────────────────────────┐
                        │        Agent (LLM)          │
                        │  Ollama / Groq / Gemini     │
                        │  tool-use loop + reports    │
                        └──────┬──────┬──────┬────────┘
                               │ MCP  │ MCP  │ MCP
                    ┌──────────┴─┐ ┌──┴───┐ ┌┴─────────┐
                    │ Neo4j MCP  │ │ OSV  │ │ GitHub   │
                    │ (graph     │ │ MCP  │ │ MCP      │
                    │  queries)  │ │      │ │ (PRs)    │
                    └──────┬─────┘ └──┬───┘ └──────────┘
                           │          │
                    ┌──────┴──────────┴───────┐
                    │   Neo4j knowledge graph │
                    │ Projects → Packages →   │
                    │ Versions ← Vulns        │
                    └─────────────────────────┘
```

1. **Ingest** — parse lockfiles/manifests from your repos into a Neo4j graph:
   projects, packages, versions, transitive dependency edges.
2. **Link** — query OSV.dev for known vulnerabilities affecting every version
   in the graph, and attach them as `(:Vulnerability)-[:AFFECTS]->(:PackageVersion)`.
3. **Watch** — the agent polls the OSV feed; a new advisory wakes it up.
4. **Reason** — deterministic Cypher finds affected projects and dependency chains;
   the LLM judges real-world severity (prod vs. dev dependency, actual version
   range in tree) and writes a plain-English impact report.
5. **Act** — the agent opens a PR bumping the dependency, with the full chain and
   justification in the description. A human approves. Always.

**Design principle:** deterministic retrieval, LLM reasoning on top. Finding affected
projects is an exact graph query — no hallucination possible. The LLM only chooses
tools, judges context, and writes for humans. That's why a free local 8B model is enough.

## Stack (everything free)

| Piece | Tech | Cost |
|---|---|---|
| Knowledge graph | Neo4j Community (Docker) or Aura free tier | $0 |
| Vulnerability data | OSV.dev + deps.dev public APIs (no keys) | $0 |
| LLM | Ollama (local) or Groq / Gemini free tiers | $0 |
| MCP servers | Python/Go, MCP SDK | $0 |
| PR automation | GitHub API | $0 |
| Hosting (later) | Cloudflare Workers free plan | $0 |

## Quickstart (Phase 1)

```bash
# 1. Start Neo4j
docker compose up -d          # browser at http://localhost:7474 (neo4j / periscope1)

# 2. Install
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# 3. Ingest a repo's dependencies into the graph
periscope ingest ~/some-repo --name my-project

# 4. Link known vulnerabilities from OSV.dev
periscope link-vulns

# 5. Ask the killer question
periscope affected GHSA-xxxx-xxxx-xxxx
periscope report                # summary of all vulns across all ingested projects
```

## Roadmap

- [x] **Phase 1 — the map.** Lockfile parsers (npm, PyPI) → Neo4j. OSV linking.
      CLI to query affected projects with full dependency chains.
- [ ] **Phase 2 — org-wide intel.** Ingest all repos of a GitHub user/org.
      Maintainer-risk signals (single maintainer, stale releases) via deps.dev.
- [ ] **Phase 3 — the agent.** MCP servers (Neo4j, OSV, GitHub) + agent loop with
      pluggable model backend (Ollama/Groq/Gemini). Plain-English impact reports.
- [ ] **Phase 4 — the hands.** OSV feed watcher; automated fix PRs with
      human-in-the-loop approval; OPA-style guardrails on writes.
- [ ] **Phase 5 — proof.** Eval harness: seed graph with historical CVEs, measure
      detection precision/recall. Dashboard. Reachability analysis (stretch).

## Repo layout

```
periscope/            Python package
  cli.py              typer CLI (ingest, link-vulns, affected, report)
  config.py           env-based settings
  graph/              Neo4j client + schema (constraints, indexes)
  ingest/             lockfile parsers + ingestion pipeline
  vuln/               OSV.dev client
mcp-servers/          Phase 3: MCP servers (Neo4j, OSV, GitHub)
agent/                Phase 3: agent loop + model adapters
tests/                pytest
```
