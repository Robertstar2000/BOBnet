import unittest
from unittest.mock import MagicMock, patch, AsyncMock, ANY
import asyncio
import os
import subprocess # For mock_stdio_transport.process spec

# Adjust import path
from utils.mcp_client import MCPClient, ToolServerConfig
# Mocked mcp library components for testing if mcp is not installed or for isolation
# These mocks should ideally mirror the actual mcp library's interface.

# --- Start Mocking mcp library for tests ---
# This allows tests to run even if 'mcp' isn't installed in the test env,
# or to ensure we're testing MCPClient logic in isolation.

# Mock for mcp.protocol.StdioServerParameters
MockStdioServerParameters = MagicMock()

# Mock for mcp.client.stdio.stdio_client transport object
mock_stdio_transport = MagicMock()
mock_stdio_transport.stdin = MagicMock() # mock a stream
mock_stdio_transport.stdout = MagicMock() # mock a stream
mock_stdio_transport.process = MagicMock(spec=subprocess.Popen) # mock Popen

# Mock for mcp.client.stdio.stdio_client itself (as an async context manager)
mock_stdio_client_instance = AsyncMock() # This is the object returned by the stdio_client constructor
mock_stdio_client_instance.__aenter__.return_value = mock_stdio_transport # stdio_client() as an async context manager yields the transport
# mock_stdio_client_instance.__aexit__ is already part of AsyncMock

# Mock for mcp.protocol.Tool
MockMCPRawTool = MagicMock()
# Example of creating an instance of the mocked tool for use in tests:
# example_tool = MockMCPRawTool()
# example_tool.name = "test_tool_from_server"
# example_tool.description = "A test tool"
# example_tool.inputSchema = {"type": "object", "properties": {"param": {"type": "string"}}}

# Mock for mcp.protocol.ClientSession
mock_client_session_instance = AsyncMock() # Async context manager
mock_client_session_instance.initialize = AsyncMock()
mock_client_session_instance.list_tools = AsyncMock(return_value=MagicMock(tools=[])) # Default to no tools
mock_client_session_instance.call_tool = AsyncMock(return_value=MagicMock(content={"result": "tool_called"}))
# mock_client_session_instance.__aexit__ is already part of AsyncMock


# Patch paths for these mocks
# These paths assume the mcp library is structured as 'mcp.protocol' and 'mcp.client.stdio'
# We patch where the object is *looked up* (i.e., in utils.mcp_client).
mcp_client_module_path = "utils.mcp_client"
# --- End Mocking mcp library ---


# Mock for google.generativeai
# We need to mock the GenerativeModel class and its methods, and the Chat object
mock_gemini_model_instance = MagicMock() # The object returned by genai.GenerativeModel()
mock_gemini_model_instance.generate_content_async = AsyncMock(return_value=MagicMock(text="Gemini response without tools"))

mock_gemini_chat_instance = AsyncMock() # The object returned by model.start_chat()
mock_gemini_chat_instance.send_message_async = AsyncMock() # Will be configured per test

# Set start_chat of the model instance to return our chat instance mock
mock_gemini_model_instance.start_chat.return_value = mock_gemini_chat_instance

# This is the constructor for GenerativeModel
mock_gemini_model_constructor = MagicMock(return_value=mock_gemini_model_instance)


# Patch where genai.GenerativeModel is looked up by mcp_client.py
@patch(f'{mcp_client_module_path}.genai.GenerativeModel', new=mock_gemini_model_constructor)
@patch(f'{mcp_client_module_path}.ClientSession', new_callable=lambda: MagicMock(return_value=mock_client_session_instance))
@patch(f'{mcp_client_module_path}.stdio_client', new_callable=lambda: MagicMock(return_value=mock_stdio_client_instance)) # stdio_client is a function returning context manager
@patch(f'{mcp_client_module_path}.StdioServerParameters', new=MockStdioServerParameters)
class TestMCPClient(unittest.IsolatedAsyncioTestCase): # Use IsolatedAsyncioTestCase for async methods

    def setUp(self):
        # Reset mocks that might hold state between tests
        mock_client_session_instance.list_tools.return_value = MagicMock(tools=[])
        mock_client_session_instance.initialize.reset_mock()
        mock_client_session_instance.call_tool.reset_mock()
        mock_client_session_instance.call_tool.return_value = MagicMock(content={"result": "tool_called"}) # reset default

        mock_gemini_model_constructor.reset_mock() # Reset the constructor mock itself
        mock_gemini_model_instance.start_chat.reset_mock()
        mock_gemini_model_instance.generate_content_async.reset_mock()
        mock_gemini_chat_instance.send_message_async.reset_mock()

        # Ensure start_chat is configured on the instance mock_gemini_model_instance
        mock_gemini_model_instance.start_chat.return_value = mock_gemini_chat_instance

        # This helps if MCPProcessManager is imported and used by MCPClient for type hints
        # but we are not testing its functionality here.
        with patch(f'{mcp_client_module_path}.MCPProcessManager', MagicMock()):
            self.client = MCPClient(model_name="test-gemini-model")

        self.mock_process_manager = MagicMock()
        self.client.set_process_manager_for_tracking(self.mock_process_manager)

        self.server_config1 = ToolServerConfig(
            name="tool_server_1",
            command="dummy_server_cmd",
            args=["arg1"],
            env={"KEY": "VAL"},
            working_directory="/test"
        )

    async def test_initialization(self, MockStdioParams, mock_stdio_client_func, MockClientSession, MockGeminiModel):
        self.assertIsNotNone(self.client._model)
        MockGeminiModel.assert_called_with(
            model_name="test-gemini-model",
            system_instruction=ANY, # Or specific string
            safety_settings=ANY # Or specific dict
        )

    async def test_connect_to_tool_server_success(self, MockStdioParams, mock_stdio_client_func, MockClientSession, MockGeminiModel):
        tool1 = MagicMock(spec=MockMCPRawTool)
        tool1.name = "server1_tool1"
        tool1.description = "Tool 1 from Server 1"
        tool1.inputSchema = {}
        mock_client_session_instance.list_tools.return_value = MagicMock(tools=[tool1])

        success = await self.client.connect_to_tool_server(self.server_config1)
        self.assertTrue(success)
        self.assertIn("tool_server_1", self.client._servers)
        self.assertEqual(self.client._tool_to_server_map["server1_tool1"], "tool_server_1")

        MockStdioParams.assert_called_with(
            command="dummy_server_cmd",
            args=["arg1"],
            env={"KEY": "VAL"},
            working_directory="/test"
        )
        mock_stdio_client_func.assert_called_with(MockStdioParams.return_value)
        MockClientSession.assert_called_with(mock_stdio_transport.stdin, mock_stdio_transport.stdout)
        self.mock_process_manager.register_active_process.assert_called_with("tool_server_1", mock_stdio_transport.process)

    async def test_connect_to_tool_server_init_fails(self, MockStdioParams, mock_stdio_client_func, MockClientSession, MockGeminiModel):
        mock_client_session_instance.initialize.side_effect = Exception("Init failed")
        success = await self.client.connect_to_tool_server(self.server_config1)
        self.assertFalse(success)
        self.assertNotIn("tool_server_1", self.client._servers)

    async def test_process_query_no_servers(self, MockStdioParams, mock_stdio_client_func, MockClientSession, MockGeminiModel):
        self.client._servers.clear()
        response_text = await self.client.process_query("hello")
        mock_gemini_model_instance.generate_content_async.assert_called_with("hello")
        self.assertIn("Gemini response without tools", response_text)
        self.assertIn("Warning: No MCP tool servers connected", response_text)

    async def test_process_query_with_tool_call(self, MockStdioParams, mock_stdio_client_func, MockClientSession, MockGeminiModel):
        tool1 = MagicMock(spec=MockMCPRawTool)
        tool1.name = "do_something"
        tool1.description = "Does something cool"
        tool1.inputSchema = {"type": "object", "properties": {"input": {"type": "string"}}}
        mock_client_session_instance.list_tools.return_value = MagicMock(tools=[tool1])
        await self.client.connect_to_tool_server(self.server_config1)

        gemini_response_tool_request = MagicMock()
        part_tool_request = MagicMock()
        part_tool_request.function_call = MagicMock(name="do_something", args={"input": "test_input"})
        part_tool_request.text = None # Ensure it's a function_call part
        gemini_response_tool_request.candidates = [MagicMock(content=MagicMock(parts=[part_tool_request]))]

        gemini_response_final_text = MagicMock()
        part_final_text = MagicMock()
        part_final_text.text = "Final answer after tool use."
        part_final_text.function_call = None # Ensure it's a text part
        gemini_response_final_text.candidates = [MagicMock(content=MagicMock(parts=[part_final_text]))]

        mock_gemini_chat_instance.send_message_async.side_effect = [
            gemini_response_tool_request,
            gemini_response_final_text
        ]
        mock_client_session_instance.call_tool.return_value = MagicMock(content={"status": "success", "detail": "Tool executed successfully"})

        log_output = await self.client.process_query("Please do something with 'test_input'")

        mock_gemini_model_instance.start_chat.assert_called_once()
        mock_gemini_chat_instance.send_message_async.assert_any_call("Please do something with 'test_input'", tools=ANY)
        mock_client_session_instance.call_tool.assert_called_with("do_something", {"input": "test_input"})

        # Check the arguments of the second call to send_message_async
        # This call sends the tool's function response back to Gemini
        second_call_args = mock_gemini_chat_instance.send_message_async.call_args_list[1]
        sent_part = second_call_args[0][0] # First positional argument of the second call
        self.assertIsNotNone(sent_part.function_response)
        self.assertEqual(sent_part.function_response.name, "do_something")
        self.assertEqual(sent_part.function_response.response, {"status": "success", "detail": "Tool executed successfully"})

        self.assertIn("**Gemini Thought:** Decided to use tool `do_something`", log_output)
        self.assertIn("**Executing Tool:** Calling `do_something`", log_output)
        self.assertIn("Final answer after tool use.", log_output)

    async def test_cleanup(self, MockStdioParams, mock_stdio_client_func, MockClientSession, MockGeminiModel):
        self.client._exit_stack.aclose = AsyncMock()
        await self.client.cleanup()
        self.client._exit_stack.aclose.assert_called_once()

if __name__ == '__main__':
    unittest.main()
