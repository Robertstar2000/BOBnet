import unittest
from unittest.mock import MagicMock, patch, AsyncMock, call
import asyncio

from agents import skills_agent
from utils.mcp_client import MCPClient

skills_agent_module_path = "agents.skills_agent"

# Mock st.session_state - this is a common pattern for testing Streamlit apps
class MockSessionState(dict):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.__dict__ = self # Allow attribute access

    def __setattr__(self, key, value):
        self[key] = value

    def __getattr__(self, key):
        try:
            return self[key]
        except KeyError:
            # For keys that might not be set initially but are checked with get(),
            # like 'mcp_client' in skills_agent.run, returning None is fine.
            # For direct attribute access that fails, raise AttributeError.
            # This behavior is generally fine for dict-like access.
            if key not in self: # Only raise if truly missing and not a dict method
                # print(f"MockSessionState: Attribute '{key}' not found, returning None implicitly or raising if not a dict method")
                # This part is tricky; for st.session_state.get('some_key'), dict.get works.
                # For st.session_state.some_key, __getattr__ is hit.
                # If we need to simulate st.session_state.get(), this mock is fine.
                # If we need to simulate direct attribute access for keys that might not exist,
                # we might return None or a specific marker.
                # For this agent, it mostly uses .get() or checks `in st.session_state`.
                 pass # Let it behave like a dict, which raises AttributeError if attr not found
            raise AttributeError(key)


class TestSkillsAgent(unittest.IsolatedAsyncioTestCase):

    def setUp(self):
        self.mock_mcp_client = AsyncMock(spec=MCPClient)
        self.mock_mcp_client.process_query = AsyncMock(return_value="Detailed log from MCPClient")

        # Mock for the ui_feedback_container
        self.mock_ui_container = MagicMock()
        self.mock_ui_container.write = MagicMock()
        self.mock_ui_container.info = MagicMock()
        self.mock_ui_container.success = MagicMock()
        self.mock_ui_container.warning = MagicMock()
        self.mock_ui_container.error = MagicMock()
        self.mock_ui_container.caption = MagicMock()


        # Patch 'st' module used by skills_agent and replace session_state
        self.patcher_st = patch(f'{skills_agent_module_path}.st', MagicMock())
        self.mock_st = self.patcher_st.start()
        self.mock_st.session_state = MockSessionState()

        # Patch asyncio.sleep
        self.patcher_asyncio_sleep = patch('asyncio.sleep', new_callable=AsyncMock)
        self.mock_asyncio_sleep = self.patcher_asyncio_sleep.start()

    def tearDown(self):
        self.patcher_st.stop()
        self.patcher_asyncio_sleep.stop()
        self.mock_st.session_state.clear()


    # --- Tests for process_one_task_cycle ---
    @patch(f'{skills_agent_module_path}.get_pending_tasks') # Note: get_pending_tasks is sync in agent_messaging
    @patch(f'{skills_agent_module_path}.update_task_status')
    async def test_process_one_task_cycle_processes_task(self, mock_update_status, mock_get_pending):
        self.mock_st.session_state.clear()
        task1 = {"message_id": "t1", "request_content": "do stuff"}
        # get_pending_tasks is synchronous, so its mock doesn't need to be AsyncMock directly,
        # but the patcher new_callable=AsyncMock was for the old async version.
        # Correcting to MagicMock if get_pending_tasks is indeed synchronous.
        # From skills_agent.py, get_pending_tasks is imported and called directly, not awaited.
        # So, it should be a simple MagicMock.
        mock_get_pending.return_value = [task1] # This is fine for a sync mock too.

        self.mock_mcp_client.process_query.reset_mock() # Ensure clean state for this method
        self.mock_mcp_client.process_query.return_value = "MCP log"


        processed = await skills_agent.process_one_task_cycle(self.mock_mcp_client, self.mock_ui_container)

        self.assertTrue(processed)
        mock_get_pending.assert_called_once_with(agent_name="skills_agent", limit=1)
        mock_update_status.assert_any_call("t1", status="processing")
        mock_update_status.assert_any_call("t1", status="complete", response_content="MCP log")
        self.mock_mcp_client.process_query.assert_called_once_with("do stuff")
        self.mock_ui_container.info.assert_any_call(unittest.mock.ANY)

    @patch(f'{skills_agent_module_path}.get_pending_tasks')
    async def test_process_one_task_cycle_no_task(self, mock_get_pending):
        self.mock_st.session_state.clear()
        mock_get_pending.return_value = []
        processed = await skills_agent.process_one_task_cycle(self.mock_mcp_client, self.mock_ui_container)
        self.assertFalse(processed)
        self.mock_ui_container.write.assert_any_call(unittest.mock.ANY) # Check for "No pending skill tasks"
        self.assertIn("No pending skill tasks found", self.mock_ui_container.write.call_args[0][0])


    # --- Tests for the run() method's looping logic ---
    @patch(f'{skills_agent_module_path}.process_one_task_cycle', new_callable=AsyncMock)
    async def test_run_loop_stops_if_not_active(self, mock_process_one_cycle):
        self.mock_st.session_state.skills_agent_processing_active = False
        self.mock_st.session_state.skills_agent_current_cycle = 0
        self.mock_st.session_state.skills_agent_max_cycles = 5

        await skills_agent.run(mcp_client=self.mock_mcp_client, ui_feedback_container=self.mock_ui_container)

        mock_process_one_cycle.assert_not_called()
        self.mock_st.rerun.assert_not_called()
        self.mock_ui_container.write.assert_any_call("Processing is stopped. Start to check for tasks.")

    @patch(f'{skills_agent_module_path}.process_one_task_cycle', new_callable=AsyncMock)
    async def test_run_loop_stops_at_max_cycles(self, mock_process_one_cycle):
        self.mock_st.session_state.skills_agent_processing_active = True
        self.mock_st.session_state.skills_agent_current_cycle = 5
        self.mock_st.session_state.skills_agent_max_cycles = 5

        await skills_agent.run(mcp_client=self.mock_mcp_client, ui_feedback_container=self.mock_ui_container)

        mock_process_one_cycle.assert_not_called()
        self.mock_st.rerun.assert_not_called()
        self.mock_ui_container.warning.assert_any_call("SkillsAgent: Reached max processing cycles (5). Stopping.")
        self.assertFalse(self.mock_st.session_state.skills_agent_processing_active)

    @patch(f'{skills_agent_module_path}.process_one_task_cycle', new_callable=AsyncMock)
    async def test_run_loop_iterates_and_reruns(self, mock_process_one_cycle):
        self.mock_st.session_state.skills_agent_processing_active = True
        self.mock_st.session_state.skills_agent_current_cycle = 0
        self.mock_st.session_state.skills_agent_max_cycles = 2
        mock_process_one_cycle.return_value = True

        await skills_agent.run(mcp_client=self.mock_mcp_client, ui_feedback_container=self.mock_ui_container)

        self.assertEqual(self.mock_st.session_state.skills_agent_current_cycle, 1)
        mock_process_one_cycle.assert_called_once_with(self.mock_mcp_client, self.mock_ui_container)
        self.mock_asyncio_sleep.assert_called_once_with(0.1)
        self.mock_st.rerun.assert_called_once()
        self.assertTrue(self.mock_st.session_state.skills_agent_processing_active)

        self.mock_st.rerun.reset_mock()
        self.mock_asyncio_sleep.reset_mock()
        mock_process_one_cycle.reset_mock()
        mock_process_one_cycle.return_value = True

        await skills_agent.run(mcp_client=self.mock_mcp_client, ui_feedback_container=self.mock_ui_container)

        self.assertEqual(self.mock_st.session_state.skills_agent_current_cycle, 2)
        mock_process_one_cycle.assert_called_once_with(self.mock_mcp_client, self.mock_ui_container)
        self.mock_asyncio_sleep.assert_called_once_with(0.1)
        self.mock_st.rerun.assert_called_once()
        self.assertTrue(self.mock_st.session_state.skills_agent_processing_active)

        self.mock_st.rerun.reset_mock()
        self.mock_asyncio_sleep.reset_mock()
        mock_process_one_cycle.reset_mock()

        await skills_agent.run(mcp_client=self.mock_mcp_client, ui_feedback_container=self.mock_ui_container)

        self.assertEqual(self.mock_st.session_state.skills_agent_current_cycle, 2)
        mock_process_one_cycle.assert_not_called()
        self.mock_st.rerun.assert_not_called()
        self.assertFalse(self.mock_st.session_state.skills_agent_processing_active)
        self.mock_ui_container.warning.assert_any_call("SkillsAgent: Reached max processing cycles (2). Stopping.")

    @patch(f'{skills_agent_module_path}.process_one_task_cycle', new_callable=AsyncMock)
    async def test_run_stops_if_process_one_task_cycle_fails_critically(self, mock_process_one_cycle):
        self.mock_st.session_state.skills_agent_processing_active = True
        self.mock_st.session_state.skills_agent_current_cycle = 0
        self.mock_st.session_state.skills_agent_max_cycles = 5
        mock_process_one_cycle.side_effect = Exception("Critical failure in task processing")

        await skills_agent.run(mcp_client=self.mock_mcp_client, ui_feedback_container=self.mock_ui_container)

        self.assertEqual(self.mock_st.session_state.skills_agent_current_cycle, 1)
        mock_process_one_cycle.assert_called_once()
        self.assertFalse(self.mock_st.session_state.skills_agent_processing_active)
        self.mock_st.rerun.assert_not_called()
        self.mock_ui_container.error.assert_any_call("Skills Agent critical error in cycle: Critical failure in task processing")

    async def test_run_uses_mcp_client_from_session_state_if_none_passed(self):
        self.mock_st.session_state.skills_agent_processing_active = True
        self.mock_st.session_state.skills_agent_current_cycle = 0
        self.mock_st.session_state.skills_agent_max_cycles = 1
        self.mock_st.session_state.mcp_client = self.mock_mcp_client

        with patch(f'{skills_agent_module_path}.process_one_task_cycle', new_callable=AsyncMock, return_value=True) as mock_poc:
            await skills_agent.run(mcp_client=None, ui_feedback_container=self.mock_ui_container)

        mock_poc.assert_called_once_with(self.mock_mcp_client, self.mock_ui_container)
        self.assertTrue(self.mock_st.session_state.skills_agent_processing_active)
        self.mock_st.rerun.assert_called_once()

    # --- Older tests for process_pending_tasks - can be kept if process_pending_tasks is still a valid public/helper method ---
    # --- Or removed if process_one_task_cycle is the new primary unit of processing logic ---
    # For now, I'll comment them out as `run` no longer directly uses `process_pending_tasks` in the same way.
    # If `process_pending_tasks` was refactored into `process_one_task_cycle`, these tests are superseded.
    # The new `process_one_task_cycle` tests above cover similar ground for single task units.

    # @patch(f'{skills_agent_module_path}.get_pending_tasks', new_callable=AsyncMock)
    # @patch(f'{skills_agent_module_path}.update_task_status')
    # async def test_process_pending_tasks_one_task(self, mock_update_task_status, mock_get_pending_tasks):
    #     # ... (original test logic - might need adjustment if process_pending_tasks changed)

    # @patch(f'{skills_agent_module_path}.get_pending_tasks', new_callable=AsyncMock)
    # @patch(f'{skills_agent_module_path}.update_task_status')
    # async def test_process_pending_tasks_dict_request_content(self, mock_update_task_status, mock_get_pending_tasks):
    #     # ... (original test logic)

    # @patch(f'{skills_agent_module_path}.get_pending_tasks', new_callable=AsyncMock)
    # @patch(f'{skills_agent_module_path}.update_task_status')
    # async def test_process_pending_tasks_no_tasks(self, mock_update_task_status, mock_get_pending_tasks):
    #     # ... (original test logic)

    # @patch(f'{skills_agent_module_path}.get_pending_tasks', new_callable=AsyncMock)
    # @patch(f'{skills_agent_module_path}.update_task_status')
    # async def test_process_pending_tasks_mcp_error(self, mock_update_task_status, mock_get_pending_tasks):
    #     # ... (original test logic)


if __name__ == '__main__':
    unittest.main()
