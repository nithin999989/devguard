from pathlib import Path

from packages.core.policy import Rules, check, project_checks


def test_checks() -> None:
    """Detect configured risks without disclosing values."""
    rules = Rules.model_validate(
        {
            "packages": [{"external": "redis", "internal": "safe"}],
            "security": {
                "no_hardcoded_secrets": "error",
                "no_sql_concatenation": "error",
                "no_pii_in_logs": "error",
                "no_vulnerable_packages": "error",
                "vulnerable_packages": ["redis"],
            },
            "logging": {
                "enforce_structured": True,
                "forbidden": ["print("],
                "required_fields": ["timestamp"],
            },
            "tech_debt": {"require_ticket_in_todos": True, "max_todo_age_days": 1},
        }
    )
    out = check(
        'import redis\npassword="hidden"\nprint(user.email)\nq="SELECT "+x\n# TODO 2000-01-01\n# TODO DG-9 2020-13-21',
        "python",
        rules,
    )
    assert {v.rule for v in out} == {
        "package",
        "vulnerable",
        "secret",
        "pii",
        "fields",
        "logging",
        "sql",
        "ticket",
        "stale",
        "date",
    }
    assert "hidden" not in str(out)
    assert out[0].replacement == "safe as redis"
    assert not check("import redist", "python", rules)


def test_project_rules(tmp_path: Path) -> None:
    """Require evidence for repository-level policies."""
    r = Rules.model_validate(
        {
            "testing": {"minimum_coverage": 90, "require_tests_for_bugfixes": True},
            "docs": {"require_runbook": True, "require_codeowners": True},
        }
    )
    assert len(project_checks(tmp_path, r, 50, True, [])) == 4
    for name in ("CODEOWNERS", "RUNBOOK.md"):
        (tmp_path / name).touch()
    assert not project_checks(tmp_path, r, 95, True, ["tests/test_api.py"])
