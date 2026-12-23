"""Command line entry point."""

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated, Literal

import typer
from rich.console import Console

from packages.core.config import Config, DevGuardError, Format, discover, load
from packages.core.fixer import fix_file
from packages.core.parser import LANGUAGES
from packages.core.policy import Violation, project_checks
from packages.core.policy import check as evaluate
from packages.core.reporter import render

app = typer.Typer(no_args_is_help=True, pretty_exceptions_enable=False)
console = Console()
SKIP = {"node_modules", "dist", "build", "__pycache__", "venv", "vendor", "target"}


def sources(path: Path) -> Iterator[Path]:
    """Prune generated directories and avoid symbolic links."""
    if path.is_file() and path.suffix in LANGUAGES and not path.is_symlink():
        yield path
    elif path.is_dir():
        for root, dirs, files in os.walk(path):
            dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.startswith("."))
            for name in sorted(files):
                file = Path(root) / name
                if file.suffix in LANGUAGES and not file.is_symlink():
                    yield file
    else:
        raise DevGuardError(f"Missing or unsupported path: {path}")


def scan(
    path: Path,
    config: Path | None = None,
    fixing: bool = False,
    dry: bool = False,
    ai: bool = False,
    coverage: float | None = None,
    bugfix: bool = False,
    changed: list[str] | None = None,
) -> tuple[list[Violation], bool]:
    """Group checks by nearest policy so monorepos respect service boundaries."""
    policies: dict[Path, Config] = {}
    rows = []
    blocked = False
    if path.is_dir() and (config or (path / "devguard.yaml").exists()):
        root = discover(path, config)
        policies[root] = load(root, Config)
    for file in sources(path):
        key = discover(file, config)
        if key not in policies:
            policies[key] = load(key, Config)
        cfg = policies[key]
        if any(file.resolve().is_relative_to(key.parent / p) for p in cfg.exclude):
            continue
        code = file.read_bytes().decode()
        language = LANGUAGES[file.suffix]
        if ai:
            from packages.core.agent import analyze

            current = analyze(code, language, cfg, key.parent, str(file))
        else:
            current = evaluate(code, language, cfg.rules, str(file))
        if fixing:
            count = fix_file(file, code, current, dry)
            if count:
                console.print(f"{'Would fix' if dry else 'Fixed'} {count} in {file}", markup=False)
                if not dry:
                    current = evaluate(file.read_bytes().decode(), language, cfg.rules, str(file))
        rows.extend(current)
        blocked |= cfg.ci_cd.block_on_error and any(v.severity == "error" for v in current)
    if path.is_dir():
        for key, cfg in policies.items():
            checks = project_checks(key.parent, cfg.rules, coverage, bugfix, changed or [])
            rows.extend(checks)
            blocked |= bool(checks) and cfg.ci_cd.block_on_error
    return rows, blocked


@app.command()
def init(template: Literal["python", "nodejs", "java"] = "python") -> None:
    """Initialize a starter policy without overwriting an existing one."""
    dest = Path("devguard.yaml")
    if dest.exists():
        raise DevGuardError("devguard.yaml already exists")
    src = Path(__file__).resolve().parents[2] / "templates" / f"{template}.yaml"
    dest.write_bytes(src.read_bytes())
    console.print(f"Created {dest}")


@app.command()
def check(
    path: Annotated[Path, typer.Argument()] = Path("."),
    config: Path | None = None,
    format: Format | None = None,
    ai: bool = False,
    coverage: float | None = typer.Option(None, min=0, max=100),
    bugfix: bool = False,
    changed: list[str] | None = None,
    fail_on: Literal["error", "warn", "never"] | None = None,
) -> None:
    """Scan sources. Return 1 on violations and 2 on configuration errors."""
    rows, blocked = scan(path, config, ai=ai, coverage=coverage, bugfix=bugfix, changed=changed)
    if not format:
        try:
            policy = discover(path, config)
        except DevGuardError:
            format = "console"
        else:
            format = load(policy, Config).ci_cd.report_format
    render(rows, format, console)
    if fail_on:
        blocked = (
            any(v.severity == "error" or (fail_on == "warn" and v.severity == "warn") for v in rows)
            and fail_on != "never"
        )
    if blocked:
        raise typer.Exit(1)


@app.command()
def fix(
    path: Annotated[Path, typer.Argument()] = Path("."),
    config: Path | None = None,
    dry_run: bool = False,
) -> None:
    """Apply configured module replacements or preview changes."""
    rows, blocked = scan(path, config, fixing=True, dry=dry_run)
    render(rows, "console", console)
    if blocked and not dry_run:
        raise typer.Exit(1)


@app.command()
def index(config: Path | None = None) -> None:
    """Build or replace the local project index."""
    from packages.core.rag import Index, local_docs

    policy = discover(Path.cwd(), config)
    cfg = load(policy, Config)
    count = Index(policy.parent, cfg).replace(local_docs(policy.parent, cfg))
    console.print(f"Indexed {count} sections for {cfg.project.name}")


@app.command()
def query(question: str, config: Path | None = None) -> None:
    """Retrieve excerpts from a project's knowledge base."""
    from packages.core.rag import Index

    policy = discover(Path.cwd(), config)
    result = Index(policy.parent, load(policy, Config)).query(question)
    console.print(result or "No matching excerpts. Run devguard index.", markup=False)


@app.command("mcp-server")
def serve(config: Path | None = None) -> None:
    """Start the editor server over standard input and output."""
    from importlib import import_module

    policy = discover(Path.cwd(), config)
    server = import_module("packages.mcp-server.server").build(policy.parent, load(policy, Config))
    server.run(transport="stdio", show_banner=False)


def main() -> None:
    """Return concise diagnostics and preserve machine-readable stdout."""
    try:
        app()
    except (DevGuardError, OSError, UnicodeError) as exc:
        Console(stderr=True).print(f"DevGuard: {exc}", markup=False, style="red")
        raise SystemExit(2) from None


if __name__ == "__main__":
    main()
