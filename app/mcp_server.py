from mcp.server import MCPServer


# Create the MediAssist MCP server.
mcp = MCPServer("MediAssist MCP Server")


@mcp.tool()
def mcp_server_status() -> dict:
    """
    Check whether the MediAssist MCP server is running.

    This is a diagnostic tool used to verify the MCP connection.
    """

    return {
        "success": True,
        "service": "MediAssist MCP Server",
        "status": "running",
        "message": "MediAssist MCP server is operational."
    }