"""Run against the installed executable to catch packaging and stdio issues."""

import asyncio
import shutil

from fastmcp import Client
from fastmcp.client.transports import StdioTransport
from rich.console import Console


async def run() -> None:
    """Verify public tool discovery and the caching example."""
    exe = shutil.which("devguard")
    assert exe
    transport = StdioTransport(
        command=exe,
        args=["mcp-server", "--config", "examples/acme-corp/payments-service/devguard.yaml"],
    )
    async with Client(transport, timeout=90) as client:
        tools = await client.list_tools()
        reply = await client.call_tool(
            "get_approved_packages", {"language": "javascript", "use_case": "caching"}
        )
        assert len(tools) == 8 and reply.data["package"] == "@acme/redis-client"
        Console().print(len(tools), "tools", reply.data)


if __name__ == "__main__":
    asyncio.run(run())
