"""Document connectors, freshness records and explicitly requested notifications."""

import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from packages.core.config import Config, DevGuardError, resolve
from packages.core.policy import Violation


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(max=4),
    retry=retry_if_exception_type((httpx.ConnectError, httpx.ConnectTimeout)),
    reraise=True,
)
def request(method: str, url: str, **kwargs: Any) -> httpx.Response:
    """Bound network waits and retry connections before any data is sent."""
    if not url.startswith("https://"):
        raise DevGuardError("Connectors require HTTPS")
    return httpx.request(method, url, timeout=15.0, **kwargs).raise_for_status()


def remote_docs(cfg: Config) -> dict[str, str]:
    """Read configured web pages, Confluence storage and Notion data sources."""
    docs: dict[str, str] = {}
    try:
        for source in cfg.knowledge_base.sources:
            if source.type == "local":
                continue
            if source.type == "url":
                for i, url in enumerate(source.urls):
                    body = request("GET", resolve(url)).text
                    docs[f"web-{len(docs)}-{i}"] = re.sub("<[^>]+>", " ", body)
                continue
            headers = {"Authorization": "Bearer " + resolve(source.token)}
            if source.type == "confluence":
                for space in source.spaces:
                    start = 0
                    while True:
                        result = request(
                            "GET",
                            resolve(source.url).rstrip("/") + "/rest/api/content",
                            headers=headers,
                            params={
                                "spaceKey": space,
                                "expand": "body.storage",
                                "start": start,
                                "limit": 50,
                            },
                        ).json()
                        for page in result["results"]:
                            docs[f"{space}/{page['title']}"] = re.sub(
                                "<[^>]+>", " ", page["body"]["storage"]["value"]
                            )
                        if not result.get("_links", {}).get("next") or not result["results"]:
                            break
                        start += len(result["results"])
            else:
                headers["Notion-Version"] = "2025-09-03"
                for db in source.database_ids:
                    base = "https://api.notion.com/v1"
                    database = request(
                        "GET", f"{base}/databases/{resolve(db)}", headers=headers
                    ).json()
                    for dataset in database["data_sources"]:
                        cursor = None
                        while True:
                            data = request(
                                "POST",
                                f"{base}/data_sources/{dataset['id']}/query",
                                headers=headers,
                                json={"start_cursor": cursor} if cursor else {},
                            ).json()
                            for page in data["results"]:
                                docs["notion/" + page["id"]] = blocks(page["id"], headers)
                            cursor = data.get("next_cursor")
                            if not cursor:
                                break
    except (httpx.HTTPError, ValueError, KeyError):
        raise DevGuardError(
            "Cannot fetch knowledge source. Check endpoint, scopes and credentials."
        ) from None
    return docs


def blocks(page: str, headers: dict[str, str]) -> str:
    """Read paginated top-level rich text from a Notion page."""
    parts: list[str] = []
    cursor = None
    while True:
        data = request(
            "GET",
            f"https://api.notion.com/v1/blocks/{page}/children",
            headers=headers,
            params={"start_cursor": cursor} if cursor else {},
        ).json()
        for item in data["results"]:
            parts.extend(x["plain_text"] for x in item[item["type"]].get("rich_text", []))
        cursor = data.get("next_cursor")
        if not cursor:
            return "\n".join(parts)


def fingerprint(docs: dict[str, str]) -> str:
    """Track content changes independently of filesystem times."""
    return hashlib.sha256(json.dumps(docs, sort_keys=True).encode()).hexdigest()


def record(root: Path, docs: dict[str, str]) -> None:
    """Store index freshness without retaining document bodies."""
    path = root / ".devguard" / "freshness.json"
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(
        json.dumps({"indexed": datetime.now(UTC).isoformat(), "digest": fingerprint(docs)})
    )


def status(root: Path, docs: dict[str, str], days: int) -> str:
    """Report whether indexed content has changed or aged out."""
    path = root / ".devguard" / "freshness.json"
    if not path.exists():
        return "Never"
    data = json.loads(path.read_text())
    age = datetime.now(UTC) - datetime.fromisoformat(data["indexed"])
    state = "stale" if age.days >= days or fingerprint(docs) != data["digest"] else "current"
    return state + " " + data["indexed"]


def notify(cfg: Config, rows: list[Violation]) -> None:
    """Deliver an aggregate summary with no source, snippets or file paths."""
    if not rows:
        return
    slack = cfg.integrations.slack
    jira = cfg.integrations.jira
    message = f"DevGuard: {cfg.project.name} has {len(rows)} findings ({sum(v.severity == 'error' for v in rows)} errors)"
    try:
        if slack:
            request("POST", resolve(slack.webhook), json={"text": message})
        if jira and jira.auto_create_tickets:
            request(
                "POST",
                resolve(jira.url).rstrip("/") + "/rest/api/3/issue",
                headers={"Authorization": "Bearer " + resolve(jira.token)},
                json={
                    "fields": {
                        "project": {"key": jira.project_key},
                        "summary": message,
                        "issuetype": {"name": "Task"},
                    }
                },
            )
    except httpx.HTTPError:
        raise DevGuardError("Notification failed. Check credentials and delivery status.") from None
