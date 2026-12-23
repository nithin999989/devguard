"""Exercise the packaged commands against a clean working tree."""

import json
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from packages.cli.main import DevGuardError, app


def test_cli_workflow(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Validate index, query, report, edit preview and policy enforcement."""
    shutil.copytree(
        "examples/acme-corp",
        tmp_path,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns(".devguard"),
    )
    runner = CliRunner()
    monkeypatch.chdir(tmp_path / "payments-service")
    monkeypatch.setenv("DEVGUARD_TEAM", "payments-team")
    assert runner.invoke(app, ["index"]).exit_code == 0
    monkeypatch.setenv("DEVGUARD_TEAM", "developers")
    assert "redis-client" in runner.invoke(app, ["query", "caching"]).output
    assert isinstance(runner.invoke(app, ["index"]).exception, DevGuardError)
    result = runner.invoke(app, ["report"])
    assert json.loads(result.output)["rules"] == {"package": 3}
    args = ["check", "src/index.js", "--format", "json"]
    assert len(json.loads(runner.invoke(app, args).output)) == 3
    assert runner.invoke(app, ["fix", "src/index.js", "--dry-run"]).exit_code == 0
    monkeypatch.setenv("DEVGUARD_TEAM", "unknown")
    assert isinstance(runner.invoke(app, ["query", "caching"]).exception, DevGuardError)
