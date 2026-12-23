from pathlib import Path

from packages.core.audit import Violation, audit


def test_audit() -> None:
    """Associate findings with owners without including raw source."""
    file = Path("examples/acme-corp/user-service/src/app.py")
    result = audit([Violation(str(file), 1, 2, "pii", "error", "remove personal data")], [file])
    assert result["ownership"][str(file)] == "platform-team" and result["pii"] == 1
