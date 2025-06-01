import streamlit as st
# import asyncio # No longer strictly needed if run() is sync and no other async ops
from typing import Dict, Any, Optional

try:
    # Assuming agent_messaging.py is in utils/
    from utils.agent_messaging import post_task_request, get_task_by_id
except ImportError:
    st.error("GoalsAgent: Failed to import agent_messaging module.")
    # Dummy functions if import fails
    def post_task_request(from_agent, to_agent, request_content, request_id=None):
        st.error("Dummy post_task_request called due to import error.")
        return "dummy_task_id_import_failed"
    def get_task_by_id(message_id):
        st.error(f"Dummy get_task_by_id called for {message_id} due to import error.")
        return {"status": "error", "response_content": "Import failed for agent_messaging"}

AGENT_NAME = "goals_agent"

# Helper to manage task ID in session state
def get_goals_agent_task_id() -> Optional[str]:
    return st.session_state.get(f"{AGENT_NAME}_current_task_id")

def set_goals_agent_task_id(task_id: Optional[str]):
    if task_id:
        st.session_state[f"{AGENT_NAME}_current_task_id"] = task_id
    elif f"{AGENT_NAME}_current_task_id" in st.session_state:
        del st.session_state[f"{AGENT_NAME}_current_task_id"]

def clear_goals_agent_task_state(): # Renamed for clarity
    set_goals_agent_task_id(None)
    # Also clear displayed task info if we store it separately
    if f"{AGENT_NAME}_displayed_task_info" in st.session_state:
        del st.session_state[f"{AGENT_NAME}_displayed_task_info"]


def run():
    st.header("🎯 Goals Agent Console")
    st.caption("My primary goal: Support sentient wellbeing via ethical AI tools.")
    st.markdown("---")

    # --- UI to initiate a task for skills_agent ---
    st.subheader("Delegate Task to Skills Agent")

    # Initialize text_area content in session_state if not present
    if f"{AGENT_NAME}_task_desc_input" not in st.session_state:
        st.session_state[f"{AGENT_NAME}_task_desc_input"] = ""

    task_description_input = st.text_area(
        "Describe the information or action needed from the Skills Agent:",
        value=st.session_state[f"{AGENT_NAME}_task_desc_input"], # Controlled component
        height=100,
        key=f"{AGENT_NAME}_task_desc_input_key", # Use a different key for the widget itself
        help="E.g., 'Find recent news and public opinion summaries about ethical AI tools.'"
    )
    # Update session_state when text_area changes (Streamlit handles this for value if key is stable)
    # Or use on_change callback if needed for more complex logic. Here, direct use of value is fine.
    # st.session_state[f"{AGENT_NAME}_task_desc_input"] = task_description_input # Not needed if value is set from session_state

    if st.button("🚀 Send Task to Skills Agent", key=f"{AGENT_NAME}_send_task_btn"):
        current_task_desc = st.session_state.get(f"{AGENT_NAME}_task_desc_input_key", "") # Get value from widget's key
        if current_task_desc: # Check the actual current value from the widget's key
            clear_goals_agent_task_state()

            request_payload = {
                "natural_language_request": current_task_desc,
                "context": "Request from Goals Agent to inform strategic objectives."
            }
            try:
                st.info(f"Sending task: '{current_task_desc[:50]}...' to skills_agent.")
                task_id = post_task_request(
                    from_agent=AGENT_NAME,
                    to_agent="skills_agent",
                    request_content=request_payload
                )
                set_goals_agent_task_id(task_id)
                st.success(f"Task successfully sent to skills_agent. Task ID: `{task_id}`. You can check its status below.")
                st.session_state[f"{AGENT_NAME}_task_desc_input_key"] = "" # Clear the input widget
                st.rerun() # Rerun to update UI immediately after sending and clearing
            except Exception as e:
                st.error(f"Failed to send task: {e}")
        else:
            st.warning("Please describe the task before sending.")

    st.markdown("---")

    # --- UI to check status of the last delegated task ---
    st.subheader("Track Delegated Task")
    current_task_id = get_goals_agent_task_id()

    if current_task_id:
        st.write(f"**Tracking Task ID:** `{current_task_id}`")

        task_info_key = f"{AGENT_NAME}_displayed_task_info"

        # Refresh button logic
        if st.button("🔄 Refresh Status", key=f"{AGENT_NAME}_refresh_task_btn"):
            try:
                task_info = get_task_by_id(current_task_id)
                st.session_state[task_info_key] = task_info
                # No rerun needed here, display logic below will use updated state
            except Exception as e:
                st.error(f"Failed to refresh task info: {e}")
                st.session_state[task_info_key] = None # Clear on error

        # Initial fetch if no info or different task ID
        if task_info_key not in st.session_state or \
           (st.session_state[task_info_key] and st.session_state[task_info_key].get("message_id") != current_task_id):
            try:
                task_info = get_task_by_id(current_task_id)
                st.session_state[task_info_key] = task_info
            except Exception as e:
                st.error(f"Failed to fetch initial task info for {current_task_id}: {e}")
                st.session_state[task_info_key] = None

        task_info_to_display = st.session_state.get(task_info_key)

        if task_info_to_display:
            status = task_info_to_display.get("status", "Unknown")
            st.info(f"**Status:** {status.capitalize()}")

            if status == "complete":
                response_content = task_info_to_display.get("response_content", "No response content.")
                st.success("**Response from Skills Agent:**")
                with st.container(height=400, border=True):
                   st.markdown(response_content if isinstance(response_content, str) else str(response_content))
            elif status == "error":
                error_response = task_info_to_display.get("response_content", {})
                error_content = error_response.get("error", "Unknown error.") if isinstance(error_response, dict) else str(error_response)
                st.error(f"**Error from Skills Agent:** {error_content}")
                if isinstance(error_response, dict):
                    error_details = error_response.get("details")
                    if error_details:
                        with st.expander("Error Details"):
                            st.code(error_details, language='text') # Use text for traceback
            elif status == "processing":
                st.warning("Task is currently being processed by the Skills Agent...")
            elif status == "pending":
                 st.info("Task is pending pickup by the Skills Agent.")

            if st.button("🗑️ Clear Tracked Task", key=f"{AGENT_NAME}_clear_task_btn"):
                clear_goals_agent_task_state()
                st.rerun()

        else:
            st.warning(f"Could not retrieve information for Task ID: `{current_task_id}`. It might have been processed, archived, or does not exist.")
            if st.button("🗑️ Clear Invalid Task ID", key=f"{AGENT_NAME}_clear_invalid_task_btn"):
                clear_goals_agent_task_state()
                st.rerun()
    else:
        st.info("No task currently being tracked by the Goals Agent.")

# if __name__ == "__main__":
#     # asyncio.run(run()) # Not directly runnable without Streamlit context for session_state
#     pass
