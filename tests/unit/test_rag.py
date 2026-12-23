from pathlib import Path

import pytest

from packages.core.config import Config, DevGuardError, load
from packages.core.rag import Index, local_docs


def test_retrieval(tmp_path: Path) -> None:
    """Retrieve real Chroma data and remove old versions."""
    root = Path("examples/acme-corp/payments-service")
    cfg = load(root / "devguard.yaml", Config)
    db = Index(tmp_path, cfg)
    assert not db.query("test")
    with pytest.raises(DevGuardError):
        db.replace({})
    assert db.replace(local_docs(root, cfg)) >= 2
    assert "@acme/redis-client" in db.query("caching sessions")
    db.replace({"new": "ledger events"})
    assert "redis" not in db.query("caching")
    cfg.project.name = "other"
    assert not Index(tmp_path, cfg).query("ledger")
    with pytest.raises(DevGuardError):
        local_docs(tmp_path, cfg)
