
import os
import sys

# Ensure src is in python path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

if __name__ == "__main__":
    try:
        from src.services.mcp_server import mcp
        print("Starting RAG MCP Server...", file=sys.stderr)
        mcp.run(transport='stdio')
    except Exception as e:
        print(f"Failed to start server: {e}", file=sys.stderr)
        sys.exit(1)
