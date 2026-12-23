"""Deterministic code and project checks. Never include secret literals in findings."""

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from packages.core.config import Rules, Severity
from packages.core.parser import Import, parse


@dataclass
class Violation:
    path: str
    line: int
    column: int
    rule: str
    severity: Severity
    message: str
    original: str | None = None
    replacement: str | None = None
    docs: str | None = None
    suggestion: str | None = None


SECRET = re.compile(
    r"""(?i)\b(?:password|passwd|api[_-]?key|secret|token|access_token)\b["']?\s*[:=]\s*['"][^'"]+['"]"""
)
LOG = re.compile(r"\b(?:console|log(?:ger)?|logging|System\.out)\.\w+\s*\(|\bprint\s*\(")
PII = re.compile(r"(?i)\b(?:e_?mail|ssn|phone|credit_card|password)\b")
SQL = re.compile(r"(?i)\b(select|delete|update|insert)\b.*(?:\+|\$\{)")
TICKET = re.compile(r"\b[A-Z][A-Z0-9]+-\d+\b")


def check(
    code: str,
    language: str,
    rules: Rules,
    path: str = "<snippet>",
    imports: list[Import] | None = None,
) -> list[Violation]:
    """Evaluate package mappings and opt-in line checks."""
    out = []
    sec = rules.security
    for item in parse(code, language) if imports is None else imports:
        for pkg in sorted(rules.packages, key=lambda p: -len(p.external)):
            if pkg.languages and language not in pkg.languages:
                continue
            sep = "." if language in ("python", "java") else "/"
            if item.name == pkg.external or item.name.startswith(pkg.external + sep):
                target = pkg.internal + item.name[len(pkg.external) :]
                if language == "python" and not item.alias and "." not in item.name:
                    target += " as " + item.name
                out.append(
                    Violation(
                        path,
                        item.line,
                        item.column,
                        "package",
                        pkg.severity,
                        f"Replace {pkg.external} with {pkg.internal}",
                        item.name,
                        target,
                        pkg.docs,
                    )
                )
                break
        if sec.no_vulnerable_packages and item.name in sec.vulnerable_packages:
            out.append(
                Violation(
                    path,
                    item.line,
                    item.column,
                    "vulnerable",
                    sec.no_vulnerable_packages,
                    "Remove known vulnerable dependency " + item.name,
                )
            )
    for n, line in enumerate(code.splitlines(), 1):

        def flag(
            rule: str, level: Severity | None, message: str, column: int = 1, line_no: int = n
        ) -> None:
            """Record a sanitized diagnostic."""
            if level:
                out.append(Violation(path, line_no, column, rule, level, message))

        if not line.lstrip().startswith(("#", "//", "*", "/*")):
            if secret := SECRET.search(line):
                flag(
                    "secret",
                    sec.no_hardcoded_secrets,
                    "Read credentials from a secret store",
                    secret.start() + 1,
                )
            if SQL.search(line):
                flag("sql", sec.no_sql_concatenation, "Use parameterized SQL")
            if LOG.search(line):
                if PII.search(line):
                    flag("pii", sec.no_pii_in_logs, "Remove personal data from logs")
                if rules.logging.enforce_structured:
                    missing = [k for k in rules.logging.required_fields if k not in line]
                    if missing:
                        flag("fields", "warn", "Missing log fields: " + ", ".join(missing))
            for word in rules.logging.forbidden:
                if re.search(r"(?<![\w.])" + re.escape(word), line):
                    flag("logging", "warn", "Use the structured logger", line.index(word) + 1)
        if re.search(r"(?:#|//|/\*|\*)\s*" + r"TODO\b", line):
            debt = rules.tech_debt
            if debt.require_ticket_in_todos and not TICKET.search(line):
                flag("ticket", "warn", "Link TODO to an issue")
            if debt.max_todo_age_days and (stamp := re.search(r"\d{4}-\d\d-\d\d", line)):
                try:
                    age = (date.today() - date.fromisoformat(stamp[0])).days
                except ValueError:
                    flag("date", "warn", "Invalid TODO date")
                else:
                    if age > debt.max_todo_age_days:
                        flag("stale", "warn", "Resolve overdue TODO")
    return sorted(out, key=lambda v: (v.line, v.column))


def project_checks(
    root: Path, rules: Rules, coverage: float | None, bugfix: bool, changed: list[str]
) -> list[Violation]:
    """Check repository artifacts and supplied CI evidence."""
    issues = []
    if rules.docs.require_runbook and not any(
        (root / name).is_file() for name in ("RUNBOOK.md", "docs/RUNBOOK.md", "docs/runbook.md")
    ):
        issues.append(("runbook", "Add a runbook"))
    if rules.docs.require_codeowners and not any(
        (root / name).is_file() for name in ("CODEOWNERS", ".github/CODEOWNERS", "docs/CODEOWNERS")
    ):
        issues.append(("owners", "Add CODEOWNERS"))
    if rules.testing.minimum_coverage and (
        coverage is None or coverage < rules.testing.minimum_coverage
    ):
        issues.append(
            ("coverage", f"Provide --coverage of at least {rules.testing.minimum_coverage:g}%")
        )
    if (
        bugfix
        and rules.testing.require_tests_for_bugfixes
        and not any(
            re.search(r"(^|[/_.-])(tests?|spec)([/_.-]|$)", p, re.IGNORECASE) for p in changed
        )
    ):
        issues.append(("tests", "Include changed tests with bug fixes"))
    return [Violation(str(root), 1, 1, key, "error", msg) for key, msg in issues]
