import tomllib
from pathlib import Path


def test_project() -> None:
    """Check the distribution exposes the requested executable."""
    data = tomllib.loads(Path("pyproject.toml").read_text())
    assert data["project"]["scripts"]["devguard"] == "packages.cli.main:main"
