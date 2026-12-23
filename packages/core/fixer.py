"""Apply precise import edits without reformatting user code."""

import ast
from pathlib import Path

from packages.core.config import DevGuardError
from packages.core.policy import Violation


def fix_file(path: Path, code: str, rows: list[Violation], dry_run: bool = False) -> int:
    """Validate all ranges against the original text before writing."""
    lines = code.splitlines(keepends=True)
    count = 0
    for v in sorted(rows, key=lambda x: (x.line, x.column), reverse=True):
        if not v.original or not v.replacement:
            continue
        line = lines[v.line - 1]
        start = v.column - 1
        if not line.startswith(v.original, start):
            raise DevGuardError(f"Stale edit at {path}:{v.line}")
        lines[v.line - 1] = line[:start] + v.replacement + line[start + len(v.original) :]
        count += 1
    updated = "".join(lines)
    if path.suffix == ".py":
        try:
            ast.parse(updated)
        except SyntaxError:
            raise DevGuardError(f"Invalid Python replacement for {path}") from None
    if count and not dry_run:
        if path.is_symlink() or path.read_bytes() != code.encode():
            raise DevGuardError(f"Refusing to overwrite changed or linked file {path}")
        path.write_bytes(updated.encode())
    return count
