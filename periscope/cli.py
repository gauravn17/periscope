"""Periscope CLI.

  periscope ingest <repo-path> --name my-project
  periscope link-vulns
  periscope affected <VULN-ID>
  periscope report
"""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from periscope.graph.client import GraphClient
from periscope.ingest.pipeline import ingest_repo
from periscope.vuln.osv import query_osv

app = typer.Typer(help="Agentic supply-chain threat intelligence.", no_args_is_help=True)
console = Console()


@app.command()
def ingest(
    repo_path: Path = typer.Argument(..., help="Path to the repo to ingest"),
    name: str = typer.Option(None, help="Project name (defaults to folder name)"),
) -> None:
    """Parse a repo's lockfiles and load its dependency tree into the graph."""
    project = name or repo_path.resolve().name
    summary = ingest_repo(repo_path, project)
    console.print(f"[bold green]Ingested[/] project [bold]{project}[/]")
    for m in summary["manifests"]:
        console.print(
            f"  {m['ecosystem']}: {m['packages']} packages, "
            f"{m['direct']} direct deps, {m['edges']} transitive edges"
        )


@app.command("link-vulns")
def link_vulns() -> None:
    """Query OSV.dev for every package version in the graph and link vulnerabilities."""
    with GraphClient() as graph:
        versions = graph.all_package_versions()
        console.print(f"Checking {len(versions)} package versions against OSV.dev...")
        vulns = query_osv(versions)
        if not vulns:
            console.print("[bold green]No known vulnerabilities found.[/]")
            return
        graph.merge_vulnerabilities(vulns)
    unique = len({v["id"] for v in vulns})
    console.print(f"[bold red]{unique} vulnerabilities[/] linked into the graph.")


@app.command()
def affected(vuln_id: str = typer.Argument(..., help="OSV/GHSA/CVE identifier")) -> None:
    """Which projects are affected by a vulnerability, and through what chain?"""
    with GraphClient() as graph:
        rows = graph.affected_projects(vuln_id)
    if not rows:
        console.print(f"[bold green]No ingested project reaches {vuln_id}.[/]")
        return
    for row in rows:
        chain = " -> ".join(row["chain"])
        console.print(f"[bold red]{row['project']}[/] -> {chain}")


@app.command()
def report() -> None:
    """Summary of all known vulnerabilities across all ingested projects."""
    with GraphClient() as graph:
        rows = graph.vulnerability_report()
    if not rows:
        console.print("[bold green]Graph is clean — no linked vulnerabilities.[/]")
        return
    table = Table(title="Periscope vulnerability report")
    table.add_column("ID", style="bold")
    table.add_column("Severity")
    table.add_column("Package")
    table.add_column("Projects affected")
    table.add_column("Summary", max_width=50)
    for r in rows:
        projects = ", ".join(p for p in r["projects"] if p) or "-"
        table.add_row(r["id"], str(r["severity"]), r["package"], projects, r["summary"] or "")
    console.print(table)


if __name__ == "__main__":
    app()
