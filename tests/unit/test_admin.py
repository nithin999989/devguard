import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from packages.cli.admin import DevGuardError, app
from packages.core.config import configured
from packages.core.rag import Index


def test_upload(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify upload authorization, revisions, visibility and project isolation."""
    shutil.copytree(
        "examples/acme-corp",
        tmp_path,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns(".devguard"),
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DEVGUARD_TEAM", "developers")
    runner = CliRunner()
    name = "payments-service"
    root = tmp_path / name
    cfg = configured(root / "devguard.yaml")
    assert cfg.rules.packages[-1].external == "stripe"
    Path("new.md").write_text("Use orchid routing for refunds")
    args = ["upload", "--project", name, "--type", "HLD", "--file", "new.md", "--version", "v3"]
    assert isinstance(runner.invoke(app, args).exception, DevGuardError)
    monkeypatch.setenv("DEVGUARD_TEAM", "payments-team")
    result = runner.invoke(app, args)
    assert not result.exception, result.exception
    assert isinstance(runner.invoke(app, args).exception, DevGuardError)
    assert runner.invoke(app, ["reindex", "--project", name]).exit_code == 0
    visible = runner.invoke(app, ["status"]).output
    assert "current" in visible and "user-service" not in visible
    monkeypatch.setenv("DEVGUARD_TEAM", "developers")
    assert "orchid" in Index(root, cfg).query("refunds")
    assert "user-service" in runner.invoke(app, ["status"]).output
    other = tmp_path / "user-service"
    assert not Index(other, configured(other / "devguard.yaml")).query("orchid")
