# MCP servers (Phase 3)

Three servers, each exposing a narrow, well-designed toolset — not raw passthrough.

| Server | Tools (planned) | Notes |
|---|---|---|
| `graph` | `affected_projects(vuln_id)`, `dependency_chain(project, package)`, `search_packages(query)`, `upgrade_impact(package, version)` | Schema-aware tools that generate Cypher internally. The agent never writes raw Cypher — tool design IS the security boundary. |
| `osv` | `latest_advisories(since)`, `get_advisory(id)`, `affected_versions(package)` | Wraps OSV.dev feed + API. |
| `github` | `open_fix_pr(repo, package, from_version, to_version, justification)`, `list_repos(org)` | Write tool requires human approval flag. |

Language: Go (resume goal) using `github.com/modelcontextprotocol/go-sdk`,
or Python `mcp` SDK to move faster. Decide when Phase 3 starts.

Once running, add them to Claude as custom connectors and query your own
dependency graph from chat.
