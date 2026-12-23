"""Import locations use one-based Unicode columns, excluding quotation marks."""

import ast
import re
from dataclasses import dataclass

from packages.core.config import DevGuardError

LANGUAGES = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".go": "go",
    ".java": "java",
}


@dataclass(frozen=True)
class Import:
    name: str
    line: int
    column: int
    alias: bool = False


TOKEN = re.compile(
    r"""//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\x60[^\x60]*\x60|[\w$]+|[^\s]""",
    re.DOTALL,
)


def parse(code: str, language: str) -> list[Import]:
    """Read absolute Python imports or tokenize static module specifiers."""
    found = []
    if language == "python":
        lines = code.splitlines()
        try:
            tree = ast.parse(code)
        except SyntaxError as exc:
            raise DevGuardError(f"Python syntax error at line {exc.lineno}") from None
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for item in node.names:
                    col = len(lines[item.lineno - 1].encode()[: item.col_offset].decode()) + 1
                    found.append(Import(item.name, item.lineno, col, item.asname is not None))
            if isinstance(node, ast.ImportFrom) and not node.level and node.module:
                start = len(lines[node.lineno - 1].encode()[: node.col_offset].decode())
                col = lines[node.lineno - 1].find(node.module, start + 4)
                if col >= 0:
                    found.append(Import(node.module, node.lineno, col + 1, True))
        return sorted(found, key=lambda i: i.line)
    if language not in LANGUAGES.values():
        raise DevGuardError(f"Unsupported language: {language}")
    tokens = [m for m in TOKEN.finditer(code) if not m[0].startswith(("//", "/*"))]
    block = False
    for i, m in enumerate(tokens):
        word = m[0]
        prev = tokens[i - 1][0] if i else ""
        before = tokens[i - 2][0] if i >= 2 else ""
        pos = m.start() + 1
        if language == "java":
            if word != "import":
                continue
            target = re.match(r"\s+(?:static\s+)?([\w.]+(?:\*)?)", code[m.end() :])
            if not target:
                continue
            name = target[1]
            pos = m.end() + target.start(1)
        else:
            if language == "go":
                if prev == "import" and word == "(":
                    block = True
                if word == ")":
                    block = False
                if not (block or prev == "import" or before == "import"):
                    continue
            elif not (
                prev in ("from", "import") or (prev == "(" and before in ("require", "import"))
            ):
                continue
            if word[0] not in "'\"\x60" or "$" + "{" in word:
                continue
            name = word[1:-1]
        found.append(Import(name, code.count("\n", 0, pos) + 1, pos - code.rfind("\n", 0, pos)))
    return found
