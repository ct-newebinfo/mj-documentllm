
import asyncio
import sys
import json
from contextlib import AsyncExitStack
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from src.services.llm_service import llm_service
from src.utils import logging

logger = logging.logger

class MCPAgent:
    def __init__(self, server_script_path: str):
        self.server_params = StdioServerParameters(
            command=sys.executable,
            args=[server_script_path],
            env=None
        )
        self.session = None
        self.exit_stack = AsyncExitStack()

    async def start(self):
        """Connect to the MCP Server"""
        logger.info("Connecting to MCP Server...")
        # Start stdio client
        transport = await self.exit_stack.enter_async_context(stdio_client(self.server_params))
        self.session = await self.exit_stack.enter_async_context(ClientSession(transport[0], transport[1]))
        await self.session.initialize()
        logger.info("Connected to MCP Server!")

    async def list_tools(self):
        """List available tools on the server"""
        if not self.session:
            raise RuntimeError("Agent not started")
        result = await self.session.list_tools()
        return result.tools

    async def call_tool(self, tool_name: str, arguments: dict):
        """Call a tool on the server"""
        if not self.session:
            raise RuntimeError("Agent not started")
        result = await self.session.call_tool(tool_name, arguments)
        return result.content

    async def chat_loop(self):
        """Interactive chat loop"""
        print("\n🤖 Local MCP Agent Started!")
        print("Type 'exit' to quit.\n")
        
        # Get available tools
        tools = await self.list_tools()
        tool_descriptions = "\n".join([f"- {t.name}: {t.description}" for t in tools])
        print(f"Available Tools:\n{tool_descriptions}\n")

        while True:
            try:
                user_input = input("\n👤 You: ")
                if user_input.lower() in ['exit', 'quit']:
                    break
                
                print("🤖 Agent: Thinking...", end="\r")
                
                # 1. Decide intent and tool usage (Simple ReAct via LLM Service)
                # We construct a prompt that asks the LLM to pick a tool or answer
                
                system_prompt = f"""You are a helpful assistant with access to the following tools:
{tool_descriptions}

To use a tool, RESPOND ONLY WITH A JSON OBJECT in this format:
{{"tool": "tool_name", "args": {{...}}}}

If you don't need a tool or have the answer, just respond with the answer text.
"""
                
                # Call LLM (We use a fast model if available, or just the default)
                # Note: llm_service._call_provider is internal, but we can use a public wrapper or just call it if we know the args.
                # Let's use a public method or the 'rag_answer' style which is generic.
                # Actually, let's use a direct prompt via the service.
                # We'll stick to a simple provider (e.g., Local or Gemini depending on config)
                
                response = llm_service._call_provider(
                    provider="Local (LM Studio)", # Defaulting to Local for speed if configured, or could make this configurable
                    model_name="qwen2.5-7b-instruct",
                    local_url="http://localhost:1234/v1",
                    api_key_input="",
                    system_prompt=system_prompt,
                    user_prompt=user_input
                )

                # 2. Check for tool call
                try:
                    # Clean response to find JSON
                    json_start = response.find('{')
                    json_end = response.rfind('}') + 1
                    if json_start >= 0 and json_end > json_start:
                        potential_json = response[json_start:json_end]
                        tool_call = json.loads(potential_json)
                        
                        if "tool" in tool_call and "args" in tool_call:
                            tool_name = tool_call["tool"]
                            tool_args = tool_call["args"]
                            
                            print(f"🤖 Agent: Calling tool `{tool_name}`...")
                            
                            # Execute Tool
                            tool_result = await self.call_tool(tool_name, tool_args)
                            
                            # Feed result back to LLM
                            tool_output_str = str(tool_result)
                            
                            print(f"🤖 Agent: Processed result. Finalizing...")
                            
                            final_input = f"""Original Question: {user_input}
Tool '{tool_name}' Output: {tool_output_str}

Please provide the final answer to the user based on this output."""
                            
                            final_response = llm_service._call_provider(
                                provider="Local (LM Studio)",
                                model_name="qwen2.5-7b-instruct",
                                local_url="http://localhost:1234/v1",
                                api_key_input="",
                                system_prompt="You are a helpful assistant. Synthesize the tool output into a clear answer.",
                                user_prompt=final_input
                            )
                            print(f"🤖 Agent: {final_response}")
                            continue
                            
                except json.JSONDecodeError:
                    pass # Not JSON, just normal text
                
                # If no tool call or execution plain response
                print(f"🤖 Agent: {response}")

            except KeyboardInterrupt:
                break
            except Exception as e:
                print(f"\n❌ Error: {e}")

    async def cleanup(self):
        await self.exit_stack.aclose()

if __name__ == "__main__":
    # Test stub
    pass
