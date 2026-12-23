from pathlib import Path

import pytest

from packages.core import agent
from packages.core.config import Config, DevGuardError, load


def test_agent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run all five graph nodes without sending requests."""
    cfg = load(Path("examples/acme-corp/payments-service/devguard.yaml"), Config)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(DevGuardError):
        agent.analyze("import 'redis'", "javascript", cfg, tmp_path, "app.js")
    monkeypatch.setattr(agent, "suggest", lambda cfg, row, ctx: "use a wrapper")
    rows = agent.analyze("import 'redis'", "javascript", cfg, tmp_path, "app.js")
    assert rows[0].suggestion == "use a wrapper"
