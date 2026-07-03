"""OSV.dev client — free public vulnerability database, no API key.

Docs: https://google.github.io/osv.dev/api/
"""

from __future__ import annotations

import httpx

from periscope.graph.schema import version_key

OSV_BATCH_URL = "https://api.osv.dev/v1/querybatch"
OSV_VULN_URL = "https://api.osv.dev/v1/vulns/{id}"
BATCH_SIZE = 500  # OSV batch limit is 1000; stay well under


def _severity_of(vuln: dict) -> str:
    """Best-effort severity extraction (OSV schema varies by source)."""
    db = vuln.get("database_specific", {})
    if isinstance(db, dict) and db.get("severity"):
        return str(db["severity"]).upper()
    for sev in vuln.get("severity", []):
        if sev.get("type", "").startswith("CVSS"):
            return f"CVSS:{sev.get('score', '?')}"
    return "UNKNOWN"


def query_osv(package_versions: list[dict]) -> list[dict]:
    """package_versions: [{ecosystem, name, version, key}] from the graph.

    Returns vuln rows ready for GraphClient.merge_vulnerabilities:
    [{id, summary, severity, details_url, affects_key}]
    """
    results: list[dict] = []
    with httpx.Client(timeout=30) as client:
        for start in range(0, len(package_versions), BATCH_SIZE):
            batch = package_versions[start : start + BATCH_SIZE]
            queries = [
                {
                    "package": {"ecosystem": pv["ecosystem"], "name": pv["name"]},
                    "version": pv["version"],
                }
                for pv in batch
            ]
            resp = client.post(OSV_BATCH_URL, json={"queries": queries})
            resp.raise_for_status()
            batch_results = resp.json().get("results", [])

            for pv, res in zip(batch, batch_results):
                for vuln_stub in res.get("vulns", []):
                    vuln_id = vuln_stub["id"]
                    detail = client.get(OSV_VULN_URL.format(id=vuln_id))
                    detail.raise_for_status()
                    vuln = detail.json()
                    results.append(
                        {
                            "id": vuln_id,
                            "summary": vuln.get("summary")
                            or vuln.get("details", "")[:200],
                            "severity": _severity_of(vuln),
                            "details_url": f"https://osv.dev/vulnerability/{vuln_id}",
                            "affects_key": pv.get("key")
                            or version_key(pv["ecosystem"], pv["name"], pv["version"]),
                        }
                    )
    return results
