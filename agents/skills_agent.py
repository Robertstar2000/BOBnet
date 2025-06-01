import streamlit as st
import asyncio
import traceback
from typing import Optional # For Optional type hint

try:
    from utils.agent_messaging import get_pending_tasks, update_task_status
    from utils.mcp_client import MCPClient
except ImportError:
    st.error("SkillsAgent: Failed to import necessary messaging or MCP client modules.")
    # Dummy functions for basic loading
    def get_pending_tasks(agent_name, limit=1): print("Warning: Using dummy get_pending_tasks"); return []
    def update_task_status(message_id, status, response_content=None): print(f"Warning: Using dummy update_task_status for {message_id}")
    class MCPClient: async def process_query(self, query): return "MCPClient not available due to import error."


AGENT_NAME = "skills_agent"

async def execute_skill_request(task_message: dict, mcp_client: MCPClient) -> str:
    request_content = task_message.get("request_content")
    if not request_content:
        return "Error: Task request_content is empty."

    prompt_for_mcp = ""
    if isinstance(request_content, dict):
        action = request_content.get('action', 'Unknown action')
        details = request_content.get('details', str(request_content))
        query = request_content.get('query', None)
        url = request_content.get('url', None)

        if action == 'search_web' and query:
            prompt_for_mcp = f"Perform a web search for: {query}"
        elif action == 'get_webpage_content' and url: # This was a tool from old puppeteer_tool.py, might not exist in MCP servers
             prompt_for_mcp = f"Get the content of the webpage: {url}" # Example, actual tool name might differ
        elif action == 'puppeteer_navigate' and url:
            prompt_for_mcp = f"Navigate to the URL: {url}"
        elif action == 'puppeteer_screenshot' and url:
            selector = request_content.get('selector')
            if selector:
                prompt_for_mcp = f"Take a screenshot of element '{selector}' at URL: {url}"
            else:
                prompt_for_mcp = f"Take a screenshot of the page at URL: {url}"
        else:
            prompt_for_mcp = f"Task from agent: Action='{action}'. Details: '{details}'."
            if query: prompt_for_mcp += f" Query='{query}'."
            if url: prompt_for_mcp += f" URL='{url}'."
    elif isinstance(request_content, str):
        prompt_for_mcp = request_content
    else:
        prompt_for_mcp = str(request_content)

    print(f"SkillsAgent: Processing prompt for MCPClient: '{prompt_for_mcp}'")
    try:
        response_log = await mcp_client.process_query(prompt_for_mcp)
        return response_log
    except Exception as e:
        print(f"SkillsAgent: Error during mcp_client.process_query: {e}\n{traceback.format_exc()}")
        return f"Error during skill execution: {str(e)}"

async def process_one_task_cycle(mcp_client: MCPClient, ui_feedback_container) -> bool:
    """
    Fetches and processes one pending task.
    Returns True if a task was found and processed (or attempted), False otherwise.
    Uses the ui_feedback_container to display live updates.
    """
    if not mcp_client:
        status_update = "SkillsAgent: MCPClient not provided. Cannot process tasks."
        print(status_update)
        if ui_feedback_container: ui_feedback_container.warning(status_update)
        return False

    pending_tasks = []
    try:
        # get_pending_tasks is synchronous in agent_messaging.py
        pending_tasks = get_pending_tasks(agent_name=AGENT_NAME, limit=1)
    except Exception as e:
        status_update = f"SkillsAgent: Error fetching pending tasks: {e}"
        print(status_update)
        traceback.print_exc()
        if ui_feedback_container: ui_feedback_container.error(status_update)
        return False # Indicate error, stop loop

    if not pending_tasks:
        if ui_feedback_container: ui_feedback_container.write(f"({datetime.now().strftime('%H:%M:%S')}) No pending skill tasks found in this cycle.")
        return False # No task found to process

    task = pending_tasks[0]
    task_id = task.get("message_id", "UnknownID")
    from_agent = task.get("from_agent", "UnknownAgent")
    content_preview = str(task.get("request_content", {}))[:100]

    summary_msg = f"({datetime.now().strftime('%H:%M:%S')}) Processing task ID: `{task_id}` from '{from_agent}'. Request: `{content_preview}...`"
    print(f"SkillsAgent: {summary_msg}")
    if ui_feedback_container: ui_feedback_container.info(summary_msg)

    try:
        # update_task_status is synchronous
        update_task_status(task_id, status="processing")
        response_data = await execute_skill_request(task, mcp_client)

        response_preview = response_data[:300] + "..." if len(response_data) > 300 else response_data
        print(f"SkillsAgent: Task {task_id} processed. Response preview: {response_preview}")
        update_task_status(task_id, status="complete", response_content=response_data)
        if ui_feedback_container: ui_feedback_container.success(f"({datetime.now().strftime('%H:%M:%S')}) Task `{task_id}` completed. Response preview (first 300 chars): `{response_preview}`")
        return True # Task was processed
    except Exception as e:
        error_msg = f"Error processing task {task_id}: {str(e)}"
        print(f"SkillsAgent: {error_msg}\n{traceback.format_exc()}")
        update_task_status(task_id, status="error", response_content={"error": error_msg, "details": traceback.format_exc()})
        if ui_feedback_container: ui_feedback_container.error(f"({datetime.now().strftime('%H:%M:%S')}) Task `{task_id}` failed: {error_msg}")
        return True # Task was attempted, even if it failed

async def run(mcp_client: Optional[MCPClient] = None, ui_feedback_container=None):
    if 'skills_agent_processing_active' not in st.session_state:
        st.session_state.skills_agent_processing_active = False
    if 'skills_agent_current_cycle' not in st.session_state:
        st.session_state.skills_agent_current_cycle = 0
    if 'skills_agent_max_cycles' not in st.session_state:
         st.session_state.skills_agent_max_cycles = 50

    if not st.session_state.skills_agent_processing_active:
        if ui_feedback_container: ui_feedback_container.write("Processing is stopped. Start to check for tasks.")
        return

    active_mcp_client = mcp_client
    if not active_mcp_client:
        active_mcp_client = st.session_state.get("mcp_client")

    if not active_mcp_client:
        msg = "SkillsAgent: MCPClient not available. Cannot run."
        if ui_feedback_container: ui_feedback_container.error(msg)
        else: print(msg)
        st.session_state.skills_agent_processing_active = False
        return

    if st.session_state.skills_agent_current_cycle >= st.session_state.skills_agent_max_cycles:
        msg = f"SkillsAgent: Reached max processing cycles ({st.session_state.skills_agent_max_cycles}). Stopping."
        if ui_feedback_container: ui_feedback_container.warning(msg)
        else: print(msg)
        st.session_state.skills_agent_processing_active = False
        return

    st.session_state.skills_agent_current_cycle += 1
    cycle_msg = f"Skills Agent: Cycle {st.session_state.skills_agent_current_cycle}/{st.session_state.skills_agent_max_cycles}."
    if ui_feedback_container: ui_feedback_container.caption(cycle_msg) # Using caption for less intrusive cycle updates
    else: print(cycle_msg)

    task_processed_this_cycle = False
    try:
        task_processed_this_cycle = await process_one_task_cycle(active_mcp_client, ui_feedback_container)
    except Exception as e:
        err_msg = f"Skills Agent critical error in cycle: {e}"
        if ui_feedback_container: ui_feedback_container.error(err_msg)
        else: print(err_msg)
        traceback.print_exc()
        st.session_state.skills_agent_processing_active = False

    if st.session_state.skills_agent_processing_active:
        print("SkillsAgent: Scheduling rerun for next cycle or check.")
        await asyncio.sleep(0.1) # Small delay
        st.rerun()
    else:
        if ui_feedback_container: ui_feedback_container.info("Skills Agent processing stopped.")

# Dummy get_pending_tasks and update_task_status if import fails (for standalone testing without full setup)
if "get_pending_tasks" not in globals():
    async def get_pending_tasks(agent_name, limit=1): return [] # Async for consistency if real one becomes async
if "update_task_status" not in globals():
    async def update_task_status(message_id, status, response_content=None): pass # Async for consistency
if "MCPClient" not in globals():
    class MCPClient: async def process_query(self, query): return "MCPClient not available."
from datetime import datetime # ensure datetime is available for feedback messages
