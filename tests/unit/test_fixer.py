from pathlib import Path

import pytest

from packages.core.fixer import DevGuardError, Violation, fix_file


def test_fix(tmp_path: Path) -> None:
    """Guard against stale edits and invalid Python."""
    p = tmp_path / "x.py"
    src = "import a, b\r\n"
    p.write_bytes(src.encode())
    edits = [
        Violation(str(p), 1, c, "package", "warn", "swap", k, "safe_" + k)
        for c, k in [(8, "a"), (11, "b")]
    ]
    assert fix_file(p, src, edits, True) == 2 and p.read_bytes() == src.encode()
    assert fix_file(p, src, edits) == 2 and p.read_bytes() == b"import safe_a, safe_b\r\n"
    with pytest.raises(DevGuardError):
        fix_file(p, src, edits)
    edits[0].replacement = "!"
    with pytest.raises(DevGuardError):
        fix_file(p, src, edits)
    with pytest.raises(DevGuardError):
        fix_file(p, "import z, b", edits)
