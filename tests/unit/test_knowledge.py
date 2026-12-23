from pathlib import Path
from typing import Any

import httpx
import pytest

from packages.core import knowledge as k
from packages.core.config import Config, DevGuardError
from packages.core.policy import Violation


def test_freshness(tmp_path: Path) -> None:
    """Check missing, fresh and changed states."""
    assert k.status(tmp_path, {}, 90) == "Never"
    k.record(tmp_path, {"a": "b"})
    assert k.status(tmp_path, {"a": "b"}, 90).startswith("current")
    assert k.status(tmp_path, {}, 90).startswith("stale")


def test_connectors(monkeypatch: pytest.MonkeyPatch) -> None:
    """Check external contracts with in-memory HTTP fixtures."""
    cfg = Config.model_validate(
        {
            "company": {"name": "a"},
            "project": {"name": "b", "team": "c"},
            "knowledge_base": {
                "sources": [
                    {"type": "url", "urls": ["https://sample"]},
                    {"type": "local", "path": "docs"},
                    {
                        "type": "confluence",
                        "url": "https://wiki",
                        "token": "fake",
                        "spaces": ["docs"],
                    },
                    {"type": "notion", "token": "fake", "database_ids": ["db"]},
                ]
            },
            "integrations": {
                "slack": {"webhook": "https://sample"},
                "jira": {
                    "url": "https://jira",
                    "token": "fake",
                    "project_key": "DG",
                    "auto_create_tickets": True,
                },
            },
        }
    )
    calls = []
    responses = [
        {"html": "docs"},
        {"results": [{"title": "HLD", "body": {"storage": {"value": "content"}}}]},
        {"data_sources": [{"id": "source"}]},
        {"results": [{"id": "page"}]},
        {"results": [{"type": "paragraph", "paragraph": {"rich_text": [{"plain_text": "text"}]}}]},
        {},
        {},
    ]

    def send(method: str, url: str, **opts: Any) -> httpx.Response:
        """Return one fixture for each outgoing call."""
        calls.append(url)
        assert opts["timeout"] > 0
        return httpx.Response(200, json=responses.pop(0), request=httpx.Request(method, url))

    monkeypatch.setattr(httpx, "request", send)
    assert len(k.remote_docs(cfg)) == 3
    k.notify(cfg, [Violation("file", 1, 1, "rule", "error", "sample")])
    assert len(calls) == 7
    with pytest.raises(DevGuardError):
        k.request("GET", "http://sample")
