"""Render one set of findings for terminals, editors and CI."""

import json
from dataclasses import asdict
from pathlib import Path
from xml.etree import ElementTree as ET

from rich.console import Console

from packages.core.config import Format
from packages.core.policy import Violation

LEVEL = {"error": "error", "warn": "warning", "info": "note"}
COLORS = {"error": "bold red", "warn": "yellow", "info": "cyan"}


def render(rows: list[Violation], fmt: Format, console: Console) -> None:
    """Write exactly one report to the selected console."""
    if fmt == "console":
        for v in rows:
            console.print(
                f"{v.path}:{v.line}:{v.column} {v.severity.upper()} [{v.rule}] {v.message}",
                style=COLORS[v.severity],
                markup=False,
                highlight=False,
            )
            if v.docs:
                console.print(v.docs, markup=False)
            if v.suggestion:
                console.print(v.suggestion, markup=False)
        console.print(f"{len(rows)} violations, {sum(v.severity == 'error' for v in rows)} errors")
        return
    if fmt == "junit":
        suite = ET.Element(
            "testsuite",
            name="DevGuard",
            tests=str(len(rows)),
            failures=str(sum(v.severity == "error" for v in rows)),
        )
        for v in rows:
            test = ET.SubElement(
                suite, "testcase", classname=v.path, name=f"{v.rule}:{v.line}:{v.column}"
            )
            ET.SubElement(
                test, "failure" if v.severity == "error" else "system-out"
            ).text = v.message
        output = ET.tostring(suite, encoding="unicode")
    elif fmt == "sarif":
        results = [
            {
                "ruleId": v.rule,
                "level": LEVEL[v.severity],
                "message": {"text": v.message},
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": Path(v.path).as_posix()},
                            "region": {"startLine": v.line, "startColumn": v.column},
                        }
                    }
                ],
            }
            for v in rows
        ]
        output = json.dumps(
            {
                "version": "2.1.0",
                "runs": [{"tool": {"driver": {"name": "DevGuard"}}, "results": results}],
            }
        )
    else:
        output = json.dumps([asdict(v) for v in rows])
    console.file.write(output + "\n")
