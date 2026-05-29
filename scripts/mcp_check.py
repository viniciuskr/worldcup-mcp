"""Smoke-test the MCP server over a real stdio session.

Spawns the server as a subprocess, performs the MCP handshake, lists the tools
and calls `most_titles` + `top_scorers` to confirm end-to-end behaviour.
"""

import asyncio
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main() -> None:
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "worldcup_mcp.server"],
        env=os.environ.copy(),
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            print("tools:", ", ".join(t.name for t in tools.tools))

            res = await session.call_tool("most_titles", {})
            print("\nmost_titles[0]:", res.structuredContent["result"][0]
                  if res.structuredContent else res.content[0].text[:120])

            res = await session.call_tool("top_scorers", {"limit": 3})
            top = res.structuredContent["result"] if res.structuredContent else None
            print("top_scorers[0]:", top[0] if top else res.content[0].text[:120])


if __name__ == "__main__":
    asyncio.run(main())
