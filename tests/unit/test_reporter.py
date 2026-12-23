import json
from io import StringIO

from rich.console import Console

from packages.core.reporter import Violation, render


def test_reports() -> None:
    """Protect machine output from wrapping and markup rendering."""
    buf = StringIO()
    console = Console(file=buf, width=20)
    rows = [Violation("test", 1, 2, "rule", "error", "a [b] & c")]
    render(rows, "json", console)
    assert json.loads(buf.getvalue())[0]["column"] == 2
    buf.seek(0)
    buf.truncate()
    render(rows, "sarif", console)
    assert json.loads(buf.getvalue())["runs"][0]["results"][0]["ruleId"] == "rule"
    render(rows, "junit", console)
    render(rows, "console", console)
    assert "&amp;" in buf.getvalue() and "ERROR" in buf.getvalue()
