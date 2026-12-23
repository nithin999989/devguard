"""Read-only project-scoped tools for AI editors."""

import re
from dataclasses import asdict
from pathlib import Path
from typing import Any

from fastmcp import FastMCP

from packages.core.config import Config, Package
from packages.core.policy import check


def build(root: Path, cfg: Config) -> FastMCP:
    """Create an isolated MCP server for a single trusted configuration."""
    mcp = FastMCP("DevGuard")

    def lookup(question: str) -> str:
        """Defer loading the vector runtime until requested."""
        from packages.core.rag import Index

        return Index(root, cfg).query(question)

    def packages(language: str) -> list[Package]:
        """Apply language restrictions to tool responses."""
        return [p for p in cfg.rules.packages if not p.languages or language.lower() in p.languages]

    @mcp.tool()
    def get_project_context(project_name: str, question: str) -> str:
        """Get relevant HLD/LLD sections for a project question."""
        if project_name != cfg.project.name:
            return "Project unavailable"
        return lookup(question) or "No relevant indexed context"

    @mcp.tool()
    def get_approved_packages(language: str, use_case: str) -> dict[str, Any]:
        """Get the approved package, version, docs and example for a use case."""
        words = set(re.findall(r"[\w@/-]+", use_case.casefold()))
        for pkg in packages(language):
            if any(
                term.casefold() in words or term.casefold() == use_case.casefold()
                for term in [pkg.external, *pkg.use_cases]
            ):
                return {
                    "package": pkg.internal,
                    "version": pkg.version,
                    "docs_url": pkg.docs,
                    "example": pkg.example,
                }
        return {"package": None}

    @mcp.tool()
    def validate_code(code: str, language: str) -> dict[str, Any]:
        """Check a snippet for violations and proposed replacements."""
        rows = check(code, language.lower(), cfg.rules)
        return {"violations": [asdict(v) for v in rows], "suggestions": [v.message for v in rows]}

    @mcp.tool()
    def get_company_standards(topic: str) -> str:
        """Retrieve the configured rules or relevant standards."""
        rules = cfg.rules.model_dump(mode="json")
        return str(rules[topic]) if topic in rules else lookup(topic) or "No indexed standard"

    @mcp.tool()
    def list_forbidden_packages(language: str) -> list[str]:
        """List dependencies that must not be used directly."""
        return [pkg.external for pkg in packages(language)]

    @mcp.tool()
    def check_api_exists(description: str) -> dict[str, Any]:
        """Find candidate API routes in matching architecture excerpts."""
        context = lookup(description)
        routes = re.findall(r"\b(?:GET|POST|PUT|DELETE|PATCH)\s+/[\w/{}.-]+", context)
        return {"exists": bool(routes), "candidates": routes, "context": context}

    @mcp.tool()
    def get_runbook(service_name: str) -> str:
        """Retrieve incident response instructions for this service."""
        if service_name != cfg.project.name:
            return "Project unavailable"
        return lookup("runbook incident escalation") or "No indexed runbook"

    @mcp.tool()
    def get_code_owner(file_path: str) -> dict[str, Any]:
        """Return the configured service owner and contact."""
        return {"file": file_path, "team": cfg.project.team, "contact": cfg.project.contact}

    return mcp
