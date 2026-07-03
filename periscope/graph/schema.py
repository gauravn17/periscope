"""Graph schema: node keys, constraints, and indexes.

Data model
----------
(:Project {name, path})
(:Package {key, ecosystem, name})                      key = "npm:lodash"
(:PackageVersion {key, ecosystem, name, version})      key = "npm:lodash@4.17.21"
(:Vulnerability {id, summary, severity, details_url})

(:Project)-[:DEPENDS_ON {scope: "prod"|"dev", direct: true}]->(:PackageVersion)
(:PackageVersion)-[:DEPENDS_ON]->(:PackageVersion)     transitive edges
(:Package)-[:HAS_VERSION]->(:PackageVersion)
(:Vulnerability)-[:AFFECTS]->(:PackageVersion)

Design note: PackageVersion is the workhorse node. Package exists so
"all versions of lodash anywhere in my org" is a one-hop query, and to hang
maintainer-risk properties on in Phase 2.
"""

CONSTRAINTS = [
    "CREATE CONSTRAINT project_name IF NOT EXISTS "
    "FOR (p:Project) REQUIRE p.name IS UNIQUE",
    "CREATE CONSTRAINT package_key IF NOT EXISTS "
    "FOR (p:Package) REQUIRE p.key IS UNIQUE",
    "CREATE CONSTRAINT package_version_key IF NOT EXISTS "
    "FOR (v:PackageVersion) REQUIRE v.key IS UNIQUE",
    "CREATE CONSTRAINT vulnerability_id IF NOT EXISTS "
    "FOR (v:Vulnerability) REQUIRE v.id IS UNIQUE",
]

INDEXES = [
    "CREATE INDEX package_version_name IF NOT EXISTS "
    "FOR (v:PackageVersion) ON (v.ecosystem, v.name)",
]


def package_key(ecosystem: str, name: str) -> str:
    return f"{ecosystem}:{name}"


def version_key(ecosystem: str, name: str, version: str) -> str:
    return f"{ecosystem}:{name}@{version}"
