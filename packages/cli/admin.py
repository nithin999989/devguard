"""Manage versioned architecture documents in a shared project workspace."""

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal

import typer
from rich.console import Console

from packages.core.config import Admin, Config, DevGuardError, Managed, configured, load
from packages.core.knowledge import record, status

app = typer.Typer(no_args_is_help=True)
console = Console()
Kind = Literal["HLD", "LLD", "RUNBOOK"]


def registry(base: Path) -> tuple[Path, Admin]:
    """Locate the nearest administrative registry."""
    for root in (base, *base.parents):
        path = root / "devguard-admin.yaml"
        if path.is_file():
            return root, load(path, Admin)
    raise DevGuardError(
        "Run from the directory containing devguard-admin.yaml or a project below it."
    )


def project_info(name: str) -> tuple[Path, Managed, Config]:
    """Authorize writes before opening project files."""
    root, admin = registry(Path.cwd())
    for entry in admin.projects:
        if entry.name == name and admin.allowed(name, True):
            folder = root / name
            return folder, entry, configured(folder / "devguard.yaml")
    raise DevGuardError("Unknown project or team lacks upload permission. Check DEVGUARD_TEAM.")


def documents(folder: Path, entry: Managed) -> dict[str, tuple[Path, str]]:
    """Read the latest uploaded revisions over registry defaults."""
    docs: dict[str, tuple[Path, str]] = {d.type: (folder / d.path, d.version) for d in entry.docs}
    manifest = folder / ".devguard" / "revisions.json"
    if manifest.exists():
        for kind, data in json.loads(manifest.read_text()).items():
            docs[kind] = (folder / ".devguard" / "versions" / data["file"], data["version"])
    return docs


def content(docs: dict[str, tuple[Path, str]]) -> dict[str, str]:
    """Label the active revision and omit missing sources."""
    return {
        f"{kind} {version}": file.read_text(encoding="utf-8")
        for kind, (file, version) in docs.items()
        if file.is_file()
    }


def rebuild(folder: Path, cfg: Config, docs: dict[str, tuple[Path, str]]) -> None:
    """Commit the latest project excerpts and mark freshness."""
    from packages.core.rag import Index

    payload = content(docs)
    missing = [kind for kind, (file, _) in docs.items() if not file.is_file()]
    if missing:
        raise DevGuardError("Missing registered documents: " + ", ".join(missing))
    count = Index(folder, cfg).replace(payload)
    record(folder, payload)
    console.print(f"Indexed {count} sections for {cfg.project.name}")


@app.command()
def upload(
    project: Annotated[str, typer.Option()],
    type: Annotated[Kind, typer.Option()],
    file: Annotated[Path, typer.Option()],
    version: str | None = None,
) -> None:
    """Save an immutable document revision and refresh project search."""
    folder, entry, cfg = project_info(project)
    version = version or datetime.now(UTC).strftime("v%Y%m%dT%H%M%S%f")
    if not re.fullmatch(r"[\w.-]{1,80}", version):
        raise DevGuardError("Invalid version label")
    data = file.read_text(encoding="utf-8")
    if not data.strip():
        raise DevGuardError("Cannot upload an empty document")
    dest = folder / ".devguard" / "versions" / f"{type}-{version}.md"
    dest.parent.mkdir(exist_ok=True, parents=True)
    if dest.exists():
        raise DevGuardError("Revision already exists. Choose another --version.")
    docs = documents(folder, entry)
    with dest.open("x", encoding="utf-8") as stream:
        stream.write(data)
    docs[type] = (dest, version)
    rebuild(folder, cfg, docs)
    manifest = dest.parent.parent / "revisions.json"
    revisions = json.loads(manifest.read_text()) if manifest.exists() else {}
    revisions[type] = {"file": dest.name, "version": version}
    temp = manifest.with_suffix(".tmp")
    temp.write_text(json.dumps(revisions))
    temp.replace(manifest)
    console.print(f"Uploaded {type} {version}")


@app.command()
def reindex(project: Annotated[str, typer.Option()]) -> None:
    """Refresh the selected project's registered documents."""
    folder, entry, cfg = project_info(project)
    rebuild(folder, cfg, documents(folder, entry))


@app.command("status")
def show_status() -> None:
    """List visible projects, active revisions and last index time."""
    root, admin = registry(Path.cwd())
    for entry in admin.projects:
        if not admin.allowed(entry.name):
            continue
        folder = root / entry.name
        cfg = configured(folder / "devguard.yaml")
        docs = documents(folder, entry)
        versions = " ".join(f"{k}={v if p.is_file() else 'missing'}" for k, (p, v) in docs.items())
        state = status(folder, content(docs), cfg.knowledge_base.stale_days)
        console.print(f"{entry.name} {versions or 'No documents'} {state}", markup=False)
