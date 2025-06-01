import unittest
from unittest.mock import MagicMock, patch, call

# Assuming goals_agent.py is in agents/
from agents import goals_agent

# Path for patching items within goals_agent module
goals_agent_module_path = "agents.goals_agent"

# To mock st.session_state effectively, we often need to patch 'streamlit' itself
# or ensure the 'st' object used by the agent is the one we're controlling.

@patch(f'{goals_agent_module_path}.st') # Patch 'st' where it's imported in goals_agent
class TestGoalsAgent(unittest.TestCase):

    def setUp(self, mock_st_global): # mock_st_global is passed due to class-level patch
        # Each test gets a fresh mock_st_global, but session_state needs careful handling
        # as it's a mutable dictionary-like object.
        # We simulate st.session_state by attaching a dictionary to our mock_st_global.
        self.mock_session_state = {}
        mock_st_global.session_state = self.mock_session_state

        # Configure common Streamlit calls that might occur during run()
        mock_st_global.header = MagicMock()
        mock_st_global.caption = MagicMock()
        mock_st_global.markdown = MagicMock()
        mock_st_global.subheader = MagicMock()
        mock_st_global.text_area = MagicMock(return_value="") # Default empty text area
        mock_st_global.button = MagicMock(return_value=False) # Default button not clicked
        mock_st_global.info = MagicMock()
        mock_st_global.success = MagicMock()
        mock_st_global.warning = MagicMock()
        mock_st_global.error = MagicMock()
        mock_st_global.container = MagicMock() # For `with st.container():`
        mock_st_global.expander = MagicMock() # For `with st.expander():`
        mock_st_global.code = MagicMock()
        mock_st_global.rerun = MagicMock()


    @patch(f'{goals_agent_module_path}.post_task_request')
    def test_run_send_task_button_click_success(self, mock_post_task_request, mock_st_global):
        # Simulate text_area having a value
        # The text_area key in goals_agent is f"{AGENT_NAME}_task_desc_input_key"
        text_area_key = f"{goals_agent.AGENT_NAME}_task_desc_input_key"
        self.mock_session_state[text_area_key] = "Test task description" # Simulate user input via session_state

        # Simulate the "Send Task" button being clicked
        # The button key is f"{AGENT_NAME}_send_task_btn"
        # We need to make st.button return True ONLY for this specific button call.
        def button_side_effect(label, key):
            if key == f"{goals_agent.AGENT_NAME}_send_task_btn":
                return True
            return False
        mock_st_global.button.side_effect = button_side_effect

        mock_post_task_request.return_value = "new_task_id_123"

        goals_agent.run() # Call the synchronous run method

        mock_post_task_request.assert_called_once_with(
            from_agent="goals_agent",
            to_agent="skills_agent",
            request_content={
                "natural_language_request": "Test task description",
                "context": "Request from Goals Agent to inform strategic objectives."
            }
        )
        self.assertEqual(self.mock_session_state.get(f"{goals_agent.AGENT_NAME}_current_task_id"), "new_task_id_123")
        mock_st_global.success.assert_any_call("Task successfully sent to skills_agent. Task ID: `new_task_id_123`. You can check its status below.")
        # Check if text area was cleared
        self.assertEqual(self.mock_session_state.get(text_area_key), "")
        mock_st_global.rerun.assert_called_once()


    @patch(f'{goals_agent_module_path}.get_task_by_id')
    def test_run_track_task_status_complete(self, mock_get_task_by_id, mock_st_global):
        # Set up session state for an existing tracked task
        task_id = "existing_task_456"
        self.mock_session_state[f"{goals_agent.AGENT_NAME}_current_task_id"] = task_id

        # Simulate the "Refresh Status" button NOT being clicked for initial display
        mock_st_global.button.return_value = False

        completed_task_response = {
            "message_id": task_id, "status": "complete",
            "response_content": "Detailed log including **Gemini Final Answer:** All good."
        }
        mock_get_task_by_id.return_value = completed_task_response

        goals_agent.run()

        mock_get_task_by_id.assert_called_with(task_id)
        mock_st_global.info.assert_any_call("**Status:** Complete")
        mock_st_global.success.assert_any_call("**Response from Skills Agent:**")
        # Check that markdown was called with the response_content within the container
        # This is tricky because st.markdown is called multiple times.
        # We rely on the structure: success call, then container, then markdown.
        # For a more robust test, one might check call_args_list of mock_st_global.markdown.

    @patch(f'{goals_agent_module_path}.get_task_by_id')
    def test_run_refresh_button_updates_status(self, mock_get_task_by_id, mock_st_global):
        task_id = "task_for_refresh"
        self.mock_session_state[f"{goals_agent.AGENT_NAME}_current_task_id"] = task_id
        self.mock_session_state[f"{goals_agent.AGENT_NAME}_displayed_task_info"] = {"message_id": task_id, "status": "processing"}

        # Simulate "Refresh" button click
        def button_side_effect_refresh(label, key):
            if key == f"{goals_agent.AGENT_NAME}_refresh_task_btn":
                return True
            return False
        mock_st_global.button.side_effect = button_side_effect_refresh

        refreshed_task_info = {"message_id": task_id, "status": "complete", "response_content": "Refreshed and complete!"}
        mock_get_task_by_id.return_value = refreshed_task_info

        goals_agent.run()

        mock_get_task_by_id.assert_called_with(task_id)
        self.assertEqual(self.mock_session_state[f"{goals_agent.AGENT_NAME}_displayed_task_info"], refreshed_task_info)
        # mock_st_global.rerun.assert_called_once() # Rerun is called by refresh button in goals_agent

    def test_run_clear_tracked_task(self, mock_st_global):
        task_id = "task_to_clear"
        self.mock_session_state[f"{goals_agent.AGENT_NAME}_current_task_id"] = task_id
        self.mock_session_state[f"{goals_agent.AGENT_NAME}_displayed_task_info"] = {"message_id": task_id, "status": "complete"}

        def button_side_effect_clear(label, key):
            if key == f"{goals_agent.AGENT_NAME}_clear_task_btn":
                return True
            return False
        mock_st_global.button.side_effect = button_side_effect_clear

        goals_agent.run()

        self.assertIsNone(self.mock_session_state.get(f"{goals_agent.AGENT_NAME}_current_task_id"))
        self.assertIsNone(self.mock_session_state.get(f"{goals_agent.AGENT_NAME}_displayed_task_info"))
        mock_st_global.rerun.assert_called_once()


if __name__ == '__main__':
    unittest.main()
