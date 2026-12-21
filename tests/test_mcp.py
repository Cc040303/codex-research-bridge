"""MCP stdio smoke test. Checks the CLI, account catalog and selection gate. No model request."""
import asyncio
import os
from pathlib import Path
import sys
import tempfile
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def main():
    server = Path(__file__).resolve().parents[1] / "codex-research-bridge/scripts/server.py"
    with tempfile.TemporaryDirectory() as root:
        params = StdioServerParameters(command=sys.executable,
            env={k:os.environ[k] for k in ("PYTHONPATH","CODEX_BIN") if k in os.environ},
            args=["-B", str(server), "--workspace", root])
        async with stdio_client(params) as streams, ClientSession(*streams) as session:
            await session.initialize()
            names = {tool.name for tool in (await session.list_tools()).tools}
            assert names == {"codex_options","codex_check","codex_run","codex_review","codex_status"}, names
            check = (await session.call_tool("codex_check", {"inputs":["missing.csv"]})).structuredContent
            assert check["status"] == "blocked" and not check["ok"],check
            check = (await session.call_tool("codex_check", {"expect":["new.pdf"]})).structuredContent
            assert check["status"] == "blocked" and not check["ok"],check
            catalog = (await session.call_tool("codex_options", {})).structuredContent
            assert catalog["ok"] and catalog["models"], catalog
            print("MCP models",len(catalog["models"]))
            for tool, opts in [("codex_run",{"task":"must not run"}),("codex_review",{})]:
                response = (await session.call_tool(tool,opts)).structuredContent
                if response.get("pending"):
                    response = (await session.call_tool("codex_status", {"job_id":response["job_id"]})).structuredContent
                assert response.get("selection_required"),response
                print(tool,"stopped before inference")
            for name, args, ok in [("codex_check", {}, True),
                                   ("codex_run", {"task":"test","write":True}, False),
                                   ("codex_run", {"task":"test","session_id":"other"}, False),
                                   ("codex_status", {"job_id":"other"}, False)]:
                r = await session.call_tool(name, args)
                print(name, r.structuredContent.get("status"))
                assert not r.isError and r.structuredContent["ok"] == ok

if __name__ == "__main__":
    asyncio.run(main())
