"""Allow `python -m app` to run the MCP server (the default entry point for MCP clients)."""

from app.mcp_server import mcp

if __name__ == "__main__":
    mcp.run()
