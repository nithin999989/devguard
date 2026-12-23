import pytest

from packages.core.parser import DevGuardError, parse


@pytest.mark.parametrize(
    ("language", "code", "names"),
    [
        (
            "python",
            "import redis as r, abc\nfrom redis.v2 import foo\nfrom . import x",
            ["redis", "abc", "redis.v2"],
        ),
        (
            "typescript",
            "/* require('fake') */ import type { X }\n from 'abc'; // import 'no'\nexport {y} from 'y'",
            ["abc", "y"],
        ),
        (
            "javascript",
            "\"import 'no'\"; import 'yes'; require('foo');import('bar')",
            ["yes", "foo", "bar"],
        ),
        ("go", 'import (\n_ "foo/bar"\n"abc"\n)\nimport x "pkg"', ["foo/bar", "abc", "pkg"]),
        ("java", "import java.net.*; import static io.acme.X;", ["java.net.*", "io.acme.X"]),
    ],
)
def test_languages(language: str, code: str, names: list[str]) -> None:
    """Verify actual source ranges for each language."""
    entries = parse(code, language)
    assert [i.name for i in entries] == names
    for item in entries:
        assert code.splitlines()[item.line - 1][item.column - 1 :].startswith(item.name)


def test_invalid() -> None:
    """Fail visibly on unsupported input."""
    for lang in ("python", "other"):
        with pytest.raises(DevGuardError):
            parse("import (", lang)
