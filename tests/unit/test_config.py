from pathlib import Path

import pytest

from packages.core.config import Config, DevGuardError, discover, load, resolve


def test_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Find parents and validate configuration without leaking secrets."""
    with pytest.raises(DevGuardError):
        discover(tmp_path)
    p = tmp_path / "devguard.yaml"
    for bad in ("[", "rules: {packages: [bad]}"):
        p.write_text(bad)
        with pytest.raises(DevGuardError):
            load(p, Config)
    body = "company: {name: A}\nproject: {name: B, team: C}\n"
    p.write_text(body)
    assert load(discover(tmp_path / "a.py"), Config).project.name == "B"
    assert discover(tmp_path, p) == p
    with pytest.raises(DevGuardError):
        resolve("${DG_TEST}")
    monkeypatch.setenv("DG_TEST", "secret")
    assert resolve("${DG_TEST}") == "secret"
    for extra in [
        "rules: {packages: [{external: x, internal: x}]}",
        "knowledge_base: {sources: [{type: local}]}",
        "rules: {testing: {minimum_coverage: 200}}",
    ]:
        p.write_text(body + extra)
        with pytest.raises(DevGuardError):
            load(p, Config)
