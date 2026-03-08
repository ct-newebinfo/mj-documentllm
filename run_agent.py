
import asyncio
import os
import sys

# Ensure src is in python path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

async def main():
    try:
        from src.services.mcp_agent import MCPAgent
        
        # Path to the MCP Server script
        server_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "run_mcp.py")
        
        agent = MCPAgent(server_path)
        
        print(f"🔌 Connecting to Local MCP Server at {server_path}...")
        await agent.start()
        
        await agent.chat_loop()
        
        await agent.cleanup()
        
    except ImportError as e:
        print(f"Error: {e}")
        print("Please ensure requirements are installed: pip install mcp")
    except Exception as e:
        print(f"Fatal Error: {e}")

if __name__ == "__main__":
    asyncio.run(main())
