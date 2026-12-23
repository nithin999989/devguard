import asyncio
from importlib import import_module
from pathlib import Path

from fastmcp import Client

from packages.core.config import Config, load
from packages.core.rag import Index, local_docs


async def exercise(tmp: Path) -> None:
    """Exercise tools through the FastMCP client protocol."""
    root = Path("examples/acme-corp/payments-service")
    cfg = load(root / "devguard.yaml", Config)
    Index(tmp, cfg).replace(local_docs(root, cfg))
    async with Client(import_module("packages.mcp-server.server").build(tmp, cfg)) as client:
        assert len(await client.list_tools()) == 8
        cases = [
            (
                "get_approved_packages",
                {"language": "javascript", "use_case": "caching"},
                "@acme/redis-client",
            ),
            ("get_approved_packages", {"language": "python", "use_case": "caching"}, "None"),
            ("list_forbidden_packages", {"language": "typescript"}, "redis"),
            ("validate_code", {"code": "import 'redis'", "language": "javascript"}, "Replace"),
            ("get_company_standards", {"topic": "security"}, "no_pii"),
            ("get_project_context", {"project_name": "other", "question": "ledger"}, "unavailable"),
            (
                "get_project_context",
                {"project_name": "payments-service", "question": "ledger"},
                "PostgreSQL",
            ),
            ("get_runbook", {"service_name": "payments-service"}, "retry"),
            ("check_api_exists", {"description": "payments authorization"}, "POST /v1/payments"),
            ("get_code_owner", {"file_path": "src/app.js"}, "payments-team"),
        ]
        for name, args, expected in cases:
            result = await client.call_tool(name, args)
            assert expected in str(result.data), (name, result)


def test_tools(tmp_path: Path) -> None:
    """Run the async tool round trip."""
    asyncio.run(exercise(tmp_path))
