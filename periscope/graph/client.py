"""Thin Neo4j wrapper with the queries Periscope needs.

Every write is idempotent (MERGE), so re-ingesting a repo is safe.
"""

from __future__ import annotations

from typing import Any

from neo4j import GraphDatabase

from periscope.config import get_settings
from periscope.graph.schema import CONSTRAINTS, INDEXES, package_key, version_key


class GraphClient:
    def __init__(self) -> None:
        s = get_settings()
        self._driver = GraphDatabase.driver(s.neo4j_uri, auth=(s.neo4j_user, s.neo4j_password))

    def close(self) -> None:
        self._driver.close()

    def __enter__(self) -> "GraphClient":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    # -- setup ---------------------------------------------------------------

    def ensure_schema(self) -> None:
        with self._driver.session() as session:
            for stmt in CONSTRAINTS + INDEXES:
                session.run(stmt)

    # -- ingestion writes ----------------------------------------------------

    def merge_project(self, name: str, path: str) -> None:
        with self._driver.session() as session:
            session.run(
                "MERGE (p:Project {name: $name}) SET p.path = $path",
                name=name, path=path,
            )

    def merge_package_versions(self, ecosystem: str, entries: list[dict]) -> None:
        """entries: [{name, version}] — creates Package and PackageVersion nodes."""
        rows = [
            {
                "pkey": package_key(ecosystem, e["name"]),
                "vkey": version_key(ecosystem, e["name"], e["version"]),
                "name": e["name"],
                "version": e["version"],
            }
            for e in entries
        ]
        with self._driver.session() as session:
            session.run(
                """
                UNWIND $rows AS row
                MERGE (p:Package {key: row.pkey})
                  ON CREATE SET p.ecosystem = $ecosystem, p.name = row.name
                MERGE (v:PackageVersion {key: row.vkey})
                  ON CREATE SET v.ecosystem = $ecosystem, v.name = row.name,
                                v.version = row.version
                MERGE (p)-[:HAS_VERSION]->(v)
                """,
                rows=rows, ecosystem=ecosystem,
            )

    def merge_project_dependencies(
        self, project: str, ecosystem: str, deps: list[dict]
    ) -> None:
        """deps: [{name, version, scope}] — direct dependencies of the project."""
        rows = [
            {
                "vkey": version_key(ecosystem, d["name"], d["version"]),
                "scope": d.get("scope", "prod"),
            }
            for d in deps
        ]
        with self._driver.session() as session:
            session.run(
                """
                MATCH (p:Project {name: $project})
                UNWIND $rows AS row
                MATCH (v:PackageVersion {key: row.vkey})
                MERGE (p)-[r:DEPENDS_ON]->(v)
                SET r.scope = row.scope, r.direct = true
                """,
                project=project, rows=rows,
            )

    def merge_version_dependencies(self, ecosystem: str, edges: list[dict]) -> None:
        """edges: [{from_name, from_version, to_name, to_version}] — transitive edges."""
        rows = [
            {
                "fkey": version_key(ecosystem, e["from_name"], e["from_version"]),
                "tkey": version_key(ecosystem, e["to_name"], e["to_version"]),
            }
            for e in edges
        ]
        with self._driver.session() as session:
            session.run(
                """
                UNWIND $rows AS row
                MATCH (a:PackageVersion {key: row.fkey})
                MATCH (b:PackageVersion {key: row.tkey})
                MERGE (a)-[:DEPENDS_ON]->(b)
                """,
                rows=rows,
            )

    def merge_vulnerabilities(self, vulns: list[dict]) -> None:
        """vulns: [{id, summary, severity, details_url, affects_key}]"""
        with self._driver.session() as session:
            session.run(
                """
                UNWIND $rows AS row
                MERGE (vuln:Vulnerability {id: row.id})
                  ON CREATE SET vuln.summary = row.summary,
                                vuln.severity = row.severity,
                                vuln.details_url = row.details_url
                WITH vuln, row
                MATCH (v:PackageVersion {key: row.affects_key})
                MERGE (vuln)-[:AFFECTS]->(v)
                """,
                rows=vulns,
            )

    # -- reads ---------------------------------------------------------------

    def all_package_versions(self) -> list[dict]:
        with self._driver.session() as session:
            result = session.run(
                "MATCH (v:PackageVersion) "
                "RETURN v.ecosystem AS ecosystem, v.name AS name, "
                "v.version AS version, v.key AS key"
            )
            return [dict(r) for r in result]

    def affected_projects(self, vuln_id: str, max_depth: int = 8) -> list[dict]:
        """The killer query: which projects reach a vulnerable version, via what chain."""
        with self._driver.session() as session:
            result = session.run(
                f"""
                MATCH (vuln:Vulnerability {{id: $vuln_id}})-[:AFFECTS]->(bad:PackageVersion)
                MATCH path = shortestPath(
                    (proj:Project)-[:DEPENDS_ON*1..{max_depth}]->(bad)
                )
                RETURN proj.name AS project,
                       [n IN nodes(path)[1..] | n.name + '@' + n.version] AS chain,
                       bad.key AS vulnerable_package
                """,
                vuln_id=vuln_id,
            )
            return [dict(r) for r in result]

    def vulnerability_report(self) -> list[dict]:
        with self._driver.session() as session:
            result = session.run(
                """
                MATCH (vuln:Vulnerability)-[:AFFECTS]->(bad:PackageVersion)
                OPTIONAL MATCH (proj:Project)-[:DEPENDS_ON*1..8]->(bad)
                RETURN vuln.id AS id, vuln.severity AS severity,
                       vuln.summary AS summary, bad.key AS package,
                       collect(DISTINCT proj.name) AS projects
                ORDER BY vuln.severity DESC
                """
            )
            return [dict(r) for r in result]
