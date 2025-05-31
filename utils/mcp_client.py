import asyncio
import sys
import os
import traceback
import json # Added for formatting tool results
from typing import Dict, List, Any, Optional, Tuple
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from typing import TYPE_CHECKING # For forward reference

import google.generativeai as genai
from google.generativeai.types import HarmCategory, HarmBlockThreshold

from dotenv import load_dotenv

try:
    from mcp.client.stdio import stdio_client
    from mcp.protocol import ClientSession, StdioServerParameters
    from mcp.protocol import Tool as MCPRawTool # To distinguish from Gemini's Tool
except ImportError:
    print("ERROR: 'mcp' library not found. Please install it using: pip install \"mcp[cli]\"")
    # Provide dummy classes if mcp is not installed, to allow basic app structure to load
    # This is primarily for development convenience if mcp isn't installed yet.
    # The application will not function correctly without the actual mcp library.
    class ClientSession: pass
    class StdioServerParameters: pass
    class MCPRawTool: pass
    def stdio_client(params): raise ImportError("MCP library not found")


# For forward reference if MCPProcessManager is in a separate file and imported
if TYPE_CHECKING:
    from .mcp_server_manager import MCPProcessManager

# Load environment variables
# Assuming .env is in the project root (parent of 'utils')
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
dotenv_path = os.path.join(project_root, '.env')
if os.path.exists(dotenv_path):
    load_dotenv(dotenv_path=dotenv_path, override=True)

gemini_api_key = os.getenv("GEMINI_API_KEY")
if not gemini_api_key:
    # This will be caught by main_app.py, but good to have a fallback message here too
    print("Warning: GEMINI_API_KEY not found in mcp_client. Functionality will be impaired.")
else:
    try:
        genai.configure(api_key=gemini_api_key)
    except Exception as e:
        print(f"Error configuring Gemini API in mcp_client: {e}")


@dataclass
class ToolServerConfig:
    name: str # e.g., "brave_search_server", "puppeteer_server"
    command: str # e.g., "npx", "python"
    args: List[str]
    env: Optional[Dict[str, str]] = None
    working_directory: Optional[str] = None
    # startup_delay: float = 2.0 # Optional delay after starting server

@dataclass
class ConnectedServerInfo:
    session: ClientSession
    raw_tools: List[MCPRawTool] = field(default_factory=list)
    gemini_tools_declaration: Optional[genai.types.Tool] = None # For all tools from this server


class MCPClient:
    def __init__(self, model_name: str = "gemini-1.5-flash-latest"):
        self._exit_stack = AsyncExitStack()
        self._model = genai.GenerativeModel(
            model_name=model_name,
            system_instruction="You are Bob Mils, a technologist and ethical futurist. Interact with tools to achieve user goals. Be concise and helpful.",
            safety_settings={
                HarmCategory.HARM_CATEGORY_HARASSMENT: HarmBlockThreshold.BLOCK_NONE,
                # Add other categories if needed, be mindful of safety.
            }
        )
        self._servers: Dict[str, ConnectedServerInfo] = {}
        self._tool_to_server_map: Dict[str, str] = {} # tool_name -> server_name
        self._process_manager_for_tracking: Optional['MCPProcessManager'] = None # Forward reference

    def set_process_manager_for_tracking(self, manager: 'MCPProcessManager'): # Use forward reference for type hint
        """Sets the process manager instance for tracking Popen objects."""
        self._process_manager_for_tracking = manager

    async def connect_to_tool_server(self, server_config: ToolServerConfig) -> bool:
        """
        Connects to an external MCP tool server using stdio.
        stdio_client will launch the process.
        """
        if server_config.name in self._servers:
            print(f"Already connected to server: {server_config.name}")
            return True

        server_params = StdioServerParameters(
            command=server_config.command,
            args=server_config.args,
            env=server_config.env if server_config.env else os.environ.copy(),
            working_directory=server_config.working_directory if server_config.working_directory else project_root
        )

        print(f"Attempting to connect to MCP server: {server_config.name} with cmd: {' '.join([server_config.command] + server_config.args)}")

        try:
            # stdio_client will launch the process.
            stdio_transport = await self._exit_stack.enter_async_context(stdio_client(server_params))

            # Get the Popen object for tracking
            process_handle = stdio_transport.process
            if self._process_manager_for_tracking:
                self._process_manager_for_tracking.register_active_process(server_config.name, process_handle)
            else:
                print(f"Warning: MCPClient does not have a process manager configured for tracking server '{server_config.name}'. Process will not be tracked by manager.")

            client_session = await self._exit_stack.enter_async_context(ClientSession(stdio_transport.stdin, stdio_transport.stdout))

            await client_session.initialize()
            mcp_raw_tools = (await client_session.list_tools()).tools

            # Store the Popen object from stdio_transport.process in ConnectedServerInfo if needed by MCPProcessManager
            # For now, MCPProcessManager doesn't directly manage these Popen objects after launch.
            self._servers[server_config.name] = ConnectedServerInfo(session=client_session, raw_tools=mcp_raw_tools)

            function_declarations = []
            for tool in mcp_raw_tools:
                self._tool_to_server_map[tool.name] = server_config.name
                function_declarations.append(genai.types.FunctionDeclaration(
                    name=tool.name,
                    description=tool.description if hasattr(tool, 'description') else "No description",
                    parameters=tool.inputSchema if hasattr(tool, 'inputSchema') else {}
                ))

            if function_declarations:
                self._servers[server_config.name].gemini_tools_declaration = genai.types.Tool(function_declarations=function_declarations)
                print(f"Connected to {server_config.name} and registered {len(mcp_raw_tools)} tools.")
                # Associate the Popen object with the server if MCPProcessManager needs it
                # e.g., self._servers[server_config.name].process_handle = stdio_transport.process
            else:
                print(f"Connected to {server_config.name}, but no tools found or declared.")

            return True
        except Exception as e:
            print(f"Error connecting to or initializing session with {server_config.name}: {e}\n{traceback.format_exc()}")
            return False

    def _get_all_gemini_tool_declarations(self) -> List[genai.types.Tool]:
        """Aggregates tool declarations from all connected servers for Gemini."""
        all_tools = []
        for server_info in self._servers.values():
            if server_info.gemini_tools_declaration:
                all_tools.append(server_info.gemini_tools_declaration)
        return all_tools

    async def process_query(self, query: str) -> str:
        """Processes a query using Gemini and tools from connected MCP servers."""
    async def process_query(self, query: str) -> str:
        """Processes a query using Gemini and tools, returning a detailed log string."""

        log_parts = [f"User Query: {query}\n\n"]

        if not self._servers:
            log_parts.append("Warning: No MCP tool servers connected. Querying Gemini without tools.\n")
            try:
                response = await self._model.generate_content_async(query)
                log_parts.append(f"Gemini Response (no tools):\n{response.text}\n")
                return "".join(log_parts)
            except Exception as e:
                log_parts.append(f"Error: Could not query Gemini. {str(e)}\n")
                return "".join(log_parts)

        gemini_tools = self._get_all_gemini_tool_declarations()
        if not gemini_tools:
            log_parts.append("Warning: Connected to servers, but no tools declared/found. Querying Gemini without tools.\n")
            try:
                response = await self._model.generate_content_async(query)
                log_parts.append(f"Gemini Response (no tools):\n{response.text}\n")
                return "".join(log_parts)
            except Exception as e:
                log_parts.append(f"Error: Could not query Gemini (no tools declared). {str(e)}\n")
                return "".join(log_parts)

        log_parts.append(f"Initializing chat with Gemini with {len(gemini_tools)} tool declarations from {len(self._servers)} servers.\n")

        chat = self._model.start_chat(enable_automatic_function_calling=False)

        try:
            response = await chat.send_message_async(query, tools=gemini_tools)
        except Exception as e:
            log_parts.append(f"Error sending initial message to Gemini: {str(e)}\n")
            return "".join(log_parts)

        turn_counter = 1
        while True:
            log_parts.append(f"\n--- Turn {turn_counter} ---\n")
            if not response.candidates:
                log_parts.append("Gemini Response Error: No candidates found.\n")
                break

            candidate = response.candidates[0]
            if not candidate.content.parts:
                finish_reason = candidate.finish_reason if hasattr(candidate, 'finish_reason') else 'Unknown'
                log_parts.append(f"Gemini Response: No content parts. Finish reason: {finish_reason}\n")
                if hasattr(candidate, 'finish_reason') and candidate.finish_reason == 'SAFETY':
                     log_parts.append("Safety Block: The response was blocked by safety filters.\n")
                break

            part = candidate.content.parts[0] # Assuming primary action is in the first part

            if part.function_call:
                fc = part.function_call
                tool_name = fc.name
                tool_args = {key: value for key, value in fc.args.items()}

                log_parts.append(f"**Gemini Thought:** Decided to use tool `{tool_name}` with arguments: `{tool_args}`\n\n")

                server_name = self._tool_to_server_map.get(tool_name)
                tool_output_data_for_gemini = None
                tool_call_log = ""

                if not server_name or server_name not in self._servers:
                    tool_call_log = f"Error: Tool `{tool_name}` requested, but its server is unknown or not connected.\n"
                    tool_output_data_for_gemini = {"error": f"Tool '{tool_name}' not found or its server is unavailable."}
                else:
                    active_session = self._servers[server_name].session
                    tool_call_log = f"**Executing Tool:** Calling `{tool_name}` on server `{server_name}` with args: `{tool_args}`\n"
                    try:
                        tool_call_result = await active_session.call_tool(tool_name, tool_args)
                        raw_tool_output = tool_call_result.content

                        # Prepare for Gemini and logging
                        if isinstance(raw_tool_output, dict):
                            tool_output_data_for_gemini = raw_tool_output # Gemini prefers dicts directly
                            tool_call_log += f"**Tool `{tool_name}` Result:**\n```json\n{json.dumps(raw_tool_output, indent=2)}\n```\n\n"
                        elif isinstance(raw_tool_output, (str, list, int, float, bool)):
                            tool_output_data_for_gemini = raw_tool_output
                            tool_call_log += f"**Tool `{tool_name}` Result:**\n```\n{raw_tool_output}\n```\n\n"
                        else:
                            tool_output_data_for_gemini = str(raw_tool_output)
                            tool_call_log += f"**Tool `{tool_name}` Result (converted to string):**\n```\n{tool_output_data_for_gemini}\n```\n\n"

                    except Exception as e:
                        error_detail = f"{e}\n{traceback.format_exc()}"
                        tool_call_log += f"Error calling tool `{tool_name}` on server `{server_name}`: {error_detail}\n"
                        tool_output_data_for_gemini = {"error": f"Error executing tool '{tool_name}': {str(e)}"}

                log_parts.append(tool_call_log)

                # Send tool response back to Gemini
                try:
                    response = await chat.send_message_async(
                        genai.types.Part(function_response=genai.types.FunctionResponse(name=tool_name, response=tool_output_data_for_gemini)),
                        tools=gemini_tools
                    )
                except Exception as e:
                    log_parts.append(f"Error sending tool result to Gemini: {str(e)}\n")
                    break # Critical error communicating with Gemini

            elif part.text:
                full_text_response = part.text
                # Aggregate text from other parts if any
                if len(candidate.content.parts) > 1:
                    for i in range(1, len(candidate.content.parts)):
                        if candidate.content.parts[i].text:
                            full_text_response += "\n" + candidate.content.parts[i].text

                log_parts.append(f"**Gemini Final Answer:**\n{full_text_response}\n")
                break # Text response means end of this processing sequence by Gemini
            else:
                log_parts.append("Gemini Response: No function call or text found in the primary part. Exiting loop.\n")
                break

            turn_counter += 1
            if turn_counter > 10: # Safety break for too many turns
                log_parts.append("Warning: Exceeded maximum tool interaction turns (10). Ending process.\n")
                break

        return "".join(log_parts)

    async def cleanup(self):
        print("Cleaning up MCPClient: Closing all server sessions...")
        await self._exit_stack.aclose() # Handles closing stdio_client transports and ClientSessions
        self._servers.clear()
        self._tool_to_server_map.clear()
        print("MCPClient cleanup complete.")

if __name__ == "__main__":
    print("MCPClient defined. To test, integrate with an application that manages MCP server processes.")
    # Example of how one might try to test this (conceptual):
    # async def example_run_standalone_test():
    #     # This requires servers (like scripts/puppeteer_mcp_server.py) to be running.
    #     # And brave_search_server (e.g., from npx @assistanttools/brave-search-mcp-server)
    #     # to be started manually in separate terminals.
    #
    #     client = MCPClient()
    #
    #     # Config for Puppeteer server (Python script)
    #     puppeteer_config = ToolServerConfig(
    #         name="puppeteer_server",
    #         command=sys.executable, # Path to Python interpreter
    #         args=[os.path.join(project_root, "scripts", "puppeteer_mcp_server.py")],
    #         working_directory=project_root
    #     )
    #
    #     # Config for Brave Search server (npm package) - assuming it's globally installed or accessible
    #     # You might need to adjust 'npx' or command if installed locally / differently
    #     brave_search_config = ToolServerConfig(
    #         name="brave_search_server",
    #         command="npx", # Or path to the executable if installed differently
    #         args=["@assistanttools/brave-search-mcp-server"],
    #         working_directory=project_root # Or wherever npx should run
    #     )
    #
    #     # Connect to servers
    #     await client.connect_to_tool_server(puppeteer_config)
    #     await client.connect_to_tool_server(brave_search_config)
    #
    #     # Process a query
    #     if client._servers: # Check if any server connected
    #         query = "What's the weather like in Paris and take a screenshot of example.com?"
    #         response_text = await client.process_query(query)
    #         print(f"\nFinal response:\n{response_text}")
    #     else:
    #         print("No servers connected, skipping query processing example.")
    #
    #     await client.cleanup()
    #
    # if os.getenv("GEMINI_API_KEY"): # Only run example if key is likely present
    #    asyncio.run(example_run_standalone_test())
    # else:
    #    print("GEMINI_API_KEY not found, skipping example run.")
