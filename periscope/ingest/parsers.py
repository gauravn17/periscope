"""Lockfile parsers.

Phase 1 supports:
- npm  : package-lock.json v2/v3 (full transitive tree, exact versions — ideal)
- PyPI : requirements.txt with exact pins (flat; transitive resolution via
         deps.dev planned for Phase 2)

Each parser returns a ParsedManifest with:
- versions : every {name, version} installed (nodes)
- direct   : the project's direct deps  [{name, version, scope}]
- edges    : version-to-version edges   [{from_name, from_version, to_name, to_version}]
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class ParsedManifest:
    ecosystem: str
    versions: list[dict] = field(default_factory=list)
    direct: list[dict] = field(default_factory=list)
    edges: list[dict] = field(default_factory=list)


# --------------------------------------------------------------------------
# npm: package-lock.json (lockfileVersion 2 or 3)
# --------------------------------------------------------------------------

def _lock_entry_name(path_key: str) -> str:
    """'node_modules/@scope/pkg' or 'node_modules/a/node_modules/b' -> package name."""
    return path_key.split("node_modules/")[-1]


def parse_package_lock(path: Path) -> ParsedManifest:
    data = json.loads(path.read_text())
    packages: dict[str, dict] = data.get("packages", {})
    if not packages:
        raise ValueError(
            f"{path} has no 'packages' map — lockfileVersion 1 is not supported. "
            "Run `npm install` with npm >= 7 to upgrade the lockfile."
        )

    manifest = ParsedManifest(ecosystem="npm")

    # installed name -> version(s). Nested keys shadow top-level ones, which is
    # how npm represents conflicting version requirements.
    installed: dict[str, list[str]] = {}
    for key, entry in packages.items():
        if key == "" or entry.get("link"):
            continue
        name = _lock_entry_name(key)
        version = entry.get("version")
        if not version:
            continue
        manifest.versions.append({"name": name, "version": version})
        installed.setdefault(name, []).append(version)

    def resolve(name: str) -> str | None:
        """Map a dependency name to an installed version.

        Approximation: when multiple versions of a package are installed we take
        the first. Exact nested-resolution (npm's node_modules shadowing rules)
        is a planned refinement — see README roadmap.
        """
        versions = installed.get(name)
        return versions[0] if versions else None

    # Direct deps come from the root entry ("").
    root = packages.get("", {})
    for scope, field_name in (("prod", "dependencies"), ("dev", "devDependencies")):
        for name in root.get(field_name, {}):
            version = resolve(name)
            if version:
                manifest.direct.append({"name": name, "version": version, "scope": scope})

    # Transitive edges: each installed entry lists its own runtime deps.
    for key, entry in packages.items():
        if key == "" or entry.get("link") or not entry.get("version"):
            continue
        from_name = _lock_entry_name(key)
        for dep_name in entry.get("dependencies", {}):
            to_version = resolve(dep_name)
            if to_version:
                manifest.edges.append(
                    {
                        "from_name": from_name,
                        "from_version": entry["version"],
                        "to_name": dep_name,
                        "to_version": to_version,
                    }
                )

    return manifest


# --------------------------------------------------------------------------
# PyPI: requirements.txt (exact pins only)
# --------------------------------------------------------------------------

_PIN_RE = re.compile(r"^\s*([A-Za-z0-9._-]+)\s*==\s*([A-Za-z0-9.!+_-]+)")


def parse_requirements_txt(path: Path) -> ParsedManifest:
    manifest = ParsedManifest(ecosystem="PyPI")
    for line in path.read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        match = _PIN_RE.match(line)
        if not match:
            continue  # unpinned lines are skipped in Phase 1
        name = match.group(1).lower().replace("_", "-")
        version = match.group(2)
        manifest.versions.append({"name": name, "version": version})
        manifest.direct.append({"name": name, "version": version, "scope": "prod"})
    return manifest


# --------------------------------------------------------------------------
# Discovery
# --------------------------------------------------------------------------

def discover_and_parse(repo_path: Path) -> list[ParsedManifest]:
    """Find and parse all supported manifests in a repo (top level only)."""
    found: list[ParsedManifest] = []
    lock = repo_path / "package-lock.json"
    reqs = repo_path / "requirements.txt"
    if lock.exists():
        found.append(parse_package_lock(lock))
    if reqs.exists():
        found.append(parse_requirements_txt(reqs))
    if not found:
        raise FileNotFoundError(
            f"No supported manifest found in {repo_path} "
            "(looked for package-lock.json, requirements.txt)"
        )
    return found
