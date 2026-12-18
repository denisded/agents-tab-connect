"""Check discovery and a complete MCP call through a disposable native host."""

import asyncio
import json

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from agents_chrome import channel
from agents_chrome.setup import executable
from test_host import read, reply


def test_mcp(native):
    async def check():
        home = str(channel.STATE.parent)
        params = StdioServerParameters(command=str(executable("mcp")), env={"HOME": home, "USERPROFILE": home})
        async with stdio_client(params) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                tools = {tool.name: tool for tool in (await session.list_tools()).tools}
                assert set(tools) == {"list_tabs", "read_tab", "open_tab", "navigate_tab", "reload_tab", "close_tab"}
                for name, tool in tools.items():
                    assert tool.annotations.readOnlyHint == (name in {"list_tabs", "read_tab"})
                result = await session.call_tool("list_tabs", {})
                assert not result.isError
                assert json.loads(result.content[0].text)["tabs"] == []

    def browser():
        message = read(native)
        assert message["job"] == {"operation": "list"}
        reply(native, {"id": message["id"], "result": {"tabs": []}})

    async def run():
        await asyncio.gather(check(), asyncio.to_thread(browser))

    asyncio.run(run())
