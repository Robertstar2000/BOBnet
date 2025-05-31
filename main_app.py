import streamlit as st
import asyncio
import os
import sys # For python executable path
import traceback

# Load environment variables
from dotenv import load_dotenv
script_dir = os.path.dirname(os.path.abspath(__file__))
project_root_from_script = os.path.dirname(script_dir)

dotenv_path_at_root = os.path.join(script_dir, '.env')
dotenv_path_one_up = os.path.join(project_root_from_script, '.env')

loaded_env_path = None
if os.path.exists(dotenv_path_at_root):
    load_dotenv(dotenv_path=dotenv_path_at_root, override=True)
    loaded_env_path = dotenv_path_at_root
elif os.path.exists(dotenv_path_one_up) and script_dir != project_root_from_script: # ensure it's actually one level up
    load_dotenv(dotenv_path=dotenv_path_one_up, override=True)
    loaded_env_path = dotenv_path_one_up

if loaded_env_path:
    print(f"Loaded .env from: {loaded_env_path}")
else:
    print(f"No .env file found at {dotenv_path_at_root} or {dotenv_path_one_up} (if applicable). Relying on pre-set environment variables.")

# Import local utilities
try:
    from utils.mcp_client import MCPClient, ToolServerConfig
    from utils.mcp_server_manager import MCPProcessManager
except ImportError as e:
    st.error(f"Failed to import necessary modules (MCPClient, ToolServerConfig, MCPProcessManager). Error: {e}")
    st.stop()
except ValueError as e:
    st.error(f"Configuration Error on import: {e}. Ensure GEMINI_API_KEY is set.")
    st.stop()

# Page Configuration
st.set_page_config(page_title="BOBnet Core v2 - MCP Edition", layout="wide", initial_sidebar_state="auto")

# --- Styling (Simplified CSS) ---
st.markdown("""
<style>
    div[data-testid="stChatInput"] input {
        border: 1px solid #ced4da;
        border-radius: 0.25rem;
        padding: 0.5em 0.75em;
    }
    div[data-testid="stMarkdownContainer"] pre {
        background-color: #f0f2f6; /* Lighter background for code blocks */
        color: #333; /* Darker text for code */
        padding: 0.8em;
        border: 1px solid #ddd;
        border-radius: 0.3em;
        overflow-x: auto;
    }
    div[data-testid="stMarkdownContainer"] code {
        font-family: monospace;
        font-size: 0.9em;
    }
</style>
""", unsafe_allow_html=True)

st.title("🤖 BOBnet Core v2 - MCP Edition")
st.caption("Powered by Gemini & External MCP Tools (Brave Search, Puppeteer)")


# --- Sidebar Refinements ---
st.sidebar.header("System Status")
gemini_api_key = os.getenv("GEMINI_API_KEY") # Used by MCPClient
brave_api_key = os.getenv("BRAVE_SEARCH_API_KEY") # For Brave MCP Server's env

with st.sidebar.expander("API Key Status", expanded=False):
    keys_ok_for_gemini = True
    if not gemini_api_key:
        st.error("🔴 Gemini API Key: NOT FOUND")
        keys_ok_for_gemini = False # This should be checked before MCP init
    else:
        st.success(f"🟢 Gemini API Key: Loaded")

    if not brave_api_key: # This key is for the Brave Search MCP Server's environment
        st.warning("🟡 Brave API Key: NOT FOUND (for Brave Server)")
    else:
        st.success(f"🟢 Brave API Key: Loaded (for Brave Server)")

# --- MCP Tool Servers Status Display (within expander) ---
with st.sidebar.expander("MCP Tool Servers Status", expanded=True):
    # This will be populated after MCP system initialization attempt
    if "tool_server_statuses" not in st.session_state:
        st.session_state.tool_server_statuses = {} # Initialize if not present

    for server_name, status_info in st.session_state.get("tool_server_statuses", {}).items():
        status_msg = status_info.get("status", "Unknown")
        tools_list = status_info.get("tools", [])
        if status_msg == "Connected":
            st.success(f"{server_name}: Connected.")
            if tools_list: st.caption(f"  Tools: {', '.join(tools_list)}")
            else: st.caption("  Tools: None found/declared.")
        elif status_msg == "Script Not Found":
            st.error(f"{server_name}: Script not found!")
        else: # Connection Failed, Shutdown, etc.
            st.error(f"{server_name}: {status_msg}")

st.sidebar.markdown("---")
# Shutdown button logic will remain here or be part of another expander

# Determine project root for working_directory if needed by servers
# If main_app.py is at root, script_dir is project_root.
# If main_app.py is in /pages or similar, project_root_from_script is project_root.
current_project_root = project_root_from_script if script_dir != project_root_from_script else script_dir
scripts_dir_path = os.path.join(current_project_root, "scripts")


# --- Initialize MCPClient and MCPProcessManager in session state ---
# Need to ensure keys_ok_for_gemini is defined before this block if it's outside expander
if "mcp_system_initialized" not in st.session_state:
    st.session_state.mcp_system_initialized = False # Default to not initialized
    st.session_state.mcp_client = None
    st.session_state.mcp_process_manager = None
    # tool_server_statuses already initialized for the expander above, or can be done here too.
    # st.session_state.tool_server_statuses = {} # Reset/ensure it's here

    # Check for Gemini API Key before attempting to initialize MCP system
    # This keys_ok_for_gemini is from the API Key expander, ensure it's run/accessible
    # For safety, re-evaluate gemini_api_key here if not relying on expander's state for this logic
    gemini_key_present_for_init = bool(os.getenv("GEMINI_API_KEY"))

    if gemini_key_present_for_init:
        try:
            manager = MCPProcessManager()
            client = MCPClient()
            client.set_process_manager_for_tracking(manager)

            st.session_state.mcp_process_manager = manager
            st.session_state.mcp_client = client

            # Get event loop for async operations during setup
            try:
                loop = asyncio.get_event_loop()
                if loop.is_closed():
                    loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(loop)
            except RuntimeError: # No current event loop in this thread
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)

            # --- Brave Search MCP Server Config & Connection ---
            brave_env = {}
            if brave_api_key:
                brave_env["BRAVE_API_KEY"] = brave_api_key

            brave_server_config = ToolServerConfig(
                name="brave_search_mcp_server",
                command="npx", # Assumes npx is in PATH
                args=["-y", "@modelcontextprotocol/server-brave-search"],
                env=brave_env if brave_env else None,
                working_directory=current_project_root
            )
            manager.add_server_config(brave_server_config)

            st.sidebar.write(f"Connecting to {brave_server_config.name}...")
            connect_brave_success = loop.run_until_complete(client.connect_to_tool_server(brave_server_config))
            if connect_brave_success:
                server_info = client._servers.get(brave_server_config.name)
                tool_names = [tool.name for tool in server_info.raw_tools] if server_info and hasattr(server_info, 'raw_tools') else []
                st.session_state.tool_server_statuses[brave_server_config.name] = {"status": "Connected", "tools": tool_names}
            else:
                st.session_state.tool_server_statuses[brave_server_config.name] = {"status": "Connection Failed", "tools": []}

            # --- Puppeteer MCP Server Config & Connection ---
            puppeteer_server_script_path = os.path.join(scripts_dir_path, "puppeteer_mcp_server.py")

            if not os.path.exists(puppeteer_server_script_path):
                st.sidebar.error(f"Puppeteer server script not found at {puppeteer_server_script_path}")
                st.session_state.tool_server_statuses["puppeteer_mcp_server"] = {"status": "Script Not Found", "tools": []}
            else:
                puppeteer_server_config = ToolServerConfig(
                    name="puppeteer_mcp_server",
                    command=sys.executable, # Use the current Python interpreter
                    args=[puppeteer_server_script_path],
                    env=os.environ.copy(), # Pass current environment
                    working_directory=scripts_dir_path # Run from scripts dir
                )
                manager.add_server_config(puppeteer_server_config)

                st.sidebar.write(f"Connecting to {puppeteer_server_config.name}...")
                connect_puppeteer_success = loop.run_until_complete(client.connect_to_tool_server(puppeteer_server_config))
                if connect_puppeteer_success:
                    server_info = client._servers.get(puppeteer_server_config.name)
                    tool_names = [tool.name for tool in server_info.raw_tools] if server_info and hasattr(server_info, 'raw_tools') else []
                    st.session_state.tool_server_statuses[puppeteer_server_config.name] = {"status": "Connected", "tools": tool_names}
                else:
                    st.session_state.tool_server_statuses[puppeteer_server_config.name] = {"status": "Connection Failed", "tools": []}

            st.session_state.mcp_system_initialized = True

        except Exception as e:
            st.error(f"Failed during MCP system setup: {e}")
            st.sidebar.error(f"MCP Setup Error!")
            print(f"MCP Setup Error: {e}\n{traceback.format_exc()}")
            st.session_state.mcp_system_initialized = False
    else: # Not gemini_key_present_for_init
        # This message will appear if Gemini key is missing, preventing MCP setup.
        # The expander for API keys will show the detailed error.
        # We ensure tool_server_statuses is empty if setup isn't attempted.
        st.session_state.tool_server_statuses = {}


# --- Chat History Initialization & Display ---
if "messages" not in st.session_state:
    st.session_state.messages = [{"role": "assistant", "content": "Hi, I'm Bob Mils. How can I assist you today?"}]
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# --- Chat Input and Processing ---
# Re-evaluate gemini_key_present for disabling chat input accurately based on current env state
gemini_key_present_for_chat = bool(os.getenv("GEMINI_API_KEY"))
chat_input_disabled = not gemini_key_present_for_chat or \
                      not st.session_state.get("mcp_system_initialized", False) or \
                      not st.session_state.get("mcp_client")

if prompt := st.chat_input("What would you like to do or research?", disabled=chat_input_disabled):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        message_placeholder = st.empty()
        full_response = ""
        if st.session_state.mcp_client:
            with st.spinner("Bob is thinking... (using Gemini and tools)"):
                try:
                    # Ensure event loop is available for this thread
                    try:
                        loop = asyncio.get_event_loop()
                        if loop.is_closed():
                            loop = asyncio.new_event_loop()
                            asyncio.set_event_loop(loop)
                    except RuntimeError: # No current event loop
                        loop = asyncio.new_event_loop()
                        asyncio.set_event_loop(loop)

                    mcp_client_instance = st.session_state.mcp_client
                    response_text = loop.run_until_complete(mcp_client_instance.process_query(prompt))
                    full_response += response_text # response_text is now the detailed log

                except Exception as e:
                    error_message = f"🔴 Error processing your request: {e}"
                    full_response += f"\n\n{error_message}" # Append to log if it exists
                    tb_str = traceback.format_exc()
                    # Display error in Streamlit UI as well for immediate visibility
                    st.error(f"Detailed error during query processing: {tb_str}")
                    print(f"Error in process_query: {tb_str}")

            # Display the log (which might contain error messages from mcp_client)
            # Simpler display logic for assistant message in main_app.py:
            # Assuming full_response is the detailed log from MCPClient.
            # MCPClient's log should not contain "▌" anymore.
            error_marker_critical = "🔴 Error"
            error_marker_tool = "Error:" # General error marker used by MCPClient for tool/server issues
            warning_marker = "Warning:"

            if error_marker_critical in full_response:
                message_placeholder.error(full_response)
            elif error_marker_tool in full_response :
                 message_placeholder.warning(full_response)
            elif warning_marker in full_response:
                message_placeholder.warning(full_response)
            else:
                message_placeholder.markdown(full_response)
        else:
            full_response = "MCP Client not available. Cannot process query."
            st.error(full_response)
            message_placeholder.error(full_response)

    st.session_state.messages.append({"role": "assistant", "content": full_response})


# --- Shutdown Button (should be outside main flow, perhaps in sidebar always) ---
if st.sidebar.button("Shutdown All Tool Servers", key="shutdown_button"):
    # Call client cleanup first
    if "mcp_client" in st.session_state and st.session_state.mcp_client:
        st.sidebar.info("Cleaning up MCP Client sessions...")
        try:
            # Get or create an event loop for cleanup
            loop = asyncio.get_event_loop()
            if loop.is_closed():
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
            loop.run_until_complete(st.session_state.mcp_client.cleanup())
            st.sidebar.success("MCP Client sessions closed.")
        except Exception as e:
            st.sidebar.error(f"Error during MCP Client cleanup: {e}")

    manager = st.session_state.get("mcp_process_manager")
    if manager:
        st.sidebar.info("Attempting to shut down all tool servers...")
        manager.stop_all_servers() # This method prints to console

        # Update statuses after attempting shutdown
        for server_name_to_update in list(st.session_state.tool_server_statuses.keys()):
            if not manager.is_server_running(server_name_to_update):
                 st.session_state.tool_server_statuses[server_name_to_update]["status"] = "Stopped."
            else:
                 st.session_state.tool_server_statuses[server_name_to_update]["status"] = "Shutdown attempted."
        st.sidebar.success("Shutdown command issued for all servers.")
        st.rerun()
    else:
        st.sidebar.warning("MCP Process Manager not found in session state.")
