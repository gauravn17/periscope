"""Ingestion pipeline: repo path -> parsed manifests -> Neo4j graph."""

from __future__ import annotations

from pathlib import Path

from periscope.graph.client import GraphClient
from periscope.ingest.parsers import discover_and_parse


def ingest_repo(repo_path: Path, project_name: str) -> dict:
    """Parse a repo's manifests and merge everything into the graph.

    Returns a summary dict for CLI display.
    """
    manifests = discover_and_parse(repo_path)
    summary = {"project": project_name, "manifests": []}

    with GraphClient() as graph:
        graph.ensure_schema()
        graph.merge_project(project_name, str(repo_path.resolve()))

        for manifest in manifests:
            graph.merge_package_versions(manifest.ecosystem, manifest.versions)
            graph.merge_project_dependencies(
                project_name, manifest.ecosystem, manifest.direct
            )
            if manifest.edges:
                graph.merge_version_dependencies(manifest.ecosystem, manifest.edges)
            summary["manifests"].append(
                {
                    "ecosystem": manifest.ecosystem,
                    "packages": len(manifest.versions),
                    "direct": len(manifest.direct),
                    "edges": len(manifest.edges),
                }
            )

    return summary
