"""Audit metadata without retaining source text."""

from collections import Counter
from pathlib import Path
from typing import Any

from packages.core.config import configured, discover
from packages.core.policy import Violation


def audit(rows: list[Violation], files: list[Path], config: Path | None = None) -> dict[str, Any]:
    """Map source files to service teams and summarize PII and secret detections."""
    owners = {}
    teams = {}
    for file in files:
        path = discover(file, config)
        if path not in teams:
            teams[path] = configured(path).project.team
        owners[str(file)] = teams[path]
    counts = Counter(v.rule for v in rows)
    return {
        "files": len(files),
        "ownership": owners,
        "pii": counts["pii"],
        "secrets": counts["secret"],
        "rules": dict(counts),
        "severity": dict(Counter(v.severity for v in rows)),
        "findings": [
            {
                "file": v.path,
                "line": v.line,
                "rule": v.rule,
                "severity": v.severity,
                "message": v.message,
            }
            for v in rows
        ],
    }
