"""MCP server exposing the service layer as tools. Run: python -m slm.agent.mcp_server"""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from slm import service

mcp = FastMCP("sovereign-liability-mapper")
for fn in service.TOOLS:
    mcp.tool()(fn)

if __name__ == "__main__":
    mcp.run()
