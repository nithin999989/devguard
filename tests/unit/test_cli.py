import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from packages.cli.main import DevGuardError, app, scan


def test_cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Preview and perform a full two-project scan in isolation."""
    shutil.copytree("examples", tmp_path / "examples")
    monkeypatch.chdir(tmp_path)
    runner = CliRunner()
    for args, status in [
        (["check", "examples"], 1),
        (["fix", "examples", "--dry-run"], 0),
        (["check", "examples", "--format", "json", "--fail-on", "never"], 0),
        (["fix", "examples"], 0),
        (["check", "examples"], 0),
        (["init"], 0),
    ]:
        result = runner.invoke(app, args)
        assert result.exit_code == status, (result.output, result.exception)
    assert not scan(Path("examples"))[0]
    assert isinstance(runner.invoke(app, ["init"]).exception, DevGuardError)
    with pytest.raises(DevGuardError):
        scan(Path("missing"))
