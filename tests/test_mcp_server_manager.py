import unittest
from unittest.mock import MagicMock, patch, call
import subprocess
import os
import signal

# Adjust import path based on where utils is relative to tests/
# Assuming project structure:
# project_root/
#   tests/
#   utils/
# If running `python -m unittest discover tests` from project_root, this should work:
from utils.mcp_server_manager import MCPProcessManager
from utils.mcp_client import ToolServerConfig # Or wherever ToolServerConfig is now defined

class TestMCPProcessManager(unittest.TestCase):

    def setUp(self):
        self.manager = MCPProcessManager()
        self.test_config1 = ToolServerConfig(
            name="server1",
            command="echo",
            args=["hello"],
            env={"TEST_ENV": "val1"},
            working_directory="/tmp"
        )
        self.test_config2 = ToolServerConfig(
            name="server2",
            command="sleep",
            args=["1"]
        )

    def test_add_and_get_server_config(self):
        self.manager.add_server_config(self.test_config1)
        retrieved_config = self.manager.get_server_config("server1")
        self.assertEqual(retrieved_config, self.test_config1)
        self.assertIsNone(self.manager.get_server_config("nonexistent"))

    def test_add_server_config_invalid(self):
        with self.assertRaises(ValueError):
            self.manager.add_server_config(ToolServerConfig(name="", command="", args=[]))

    @patch('subprocess.Popen')
    def test_register_active_process_and_is_running(self, mock_popen_constructor):
        mock_process = MagicMock(spec=subprocess.Popen)
        mock_process.pid = 1234
        mock_process.poll.return_value = None # Simulate running

        # mock_popen_constructor.return_value = mock_process # Not needed as we pass Popen obj directly

        self.manager.register_active_process("server1", mock_process)
        self.assertTrue(self.manager.is_server_running("server1"))

        # Simulate process terminated
        mock_process.poll.return_value = 0
        self.assertFalse(self.manager.is_server_running("server1"))
        # Check if it was cleaned up from active_processes after being found terminated
        self.assertNotIn("server1", self.manager._active_processes)

    def test_is_server_running_not_present(self):
        self.assertFalse(self.manager.is_server_running("nonexistent"))

    @patch('subprocess.Popen')
    def test_stop_server_running_posix(self, mock_popen_constructor):
        mock_process = MagicMock(spec=subprocess.Popen)
        mock_process.pid = 1234
        mock_process.poll.return_value = None # Simulate running

        self.manager.register_active_process("server1", mock_process)

        with patch('os.name', 'posix'): # Simulate POSIX
            self.manager.stop_server("server1", timeout_seconds=0.1)

        # In MCPProcessManager, for posix, it calls process.terminate()
        mock_process.terminate.assert_called_once()
        mock_process.wait.assert_called_once_with(timeout=0.1)
        self.assertNotIn("server1", self.manager._active_processes)

    @patch('subprocess.Popen')
    def test_stop_server_running_windows(self, mock_popen_constructor):
        mock_process = MagicMock(spec=subprocess.Popen)
        mock_process.pid = 1234
        mock_process.poll.return_value = None # Simulate running

        self.manager.register_active_process("server1", mock_process)

        with patch('os.name', 'nt'): # Simulate Windows
            self.manager.stop_server("server1", timeout_seconds=0.1)

        # In MCPProcessManager, for Windows, it calls process.terminate()
        mock_process.terminate.assert_called_once()
        mock_process.wait.assert_called_once_with(timeout=0.1)
        self.assertNotIn("server1", self.manager._active_processes)


    @patch('subprocess.Popen')
    def test_stop_server_force_kill(self, mock_popen_constructor):
        mock_process = MagicMock(spec=subprocess.Popen)
        mock_process.pid = 1234
        mock_process.poll.return_value = None # Simulate running
        mock_process.wait.side_effect = subprocess.TimeoutExpired(cmd="cmd", timeout=0.1)

        self.manager.register_active_process("server1", mock_process)

        with patch('os.name', 'posix'): # Test with POSIX
            self.manager.stop_server("server1", timeout_seconds=0.1)

        mock_process.terminate.assert_called_once() # First terminate
        mock_process.wait.assert_called_once_with(timeout=0.1) # Wait for terminate
        mock_process.kill.assert_called_once() # Then kill
        # process.wait() should be called again after kill
        self.assertEqual(mock_process.wait.call_count, 2)
        self.assertNotIn("server1", self.manager._active_processes)

    def test_stop_server_not_running(self):
        mock_process = MagicMock(spec=subprocess.Popen)
        mock_process.pid = 1234
        mock_process.poll.return_value = 1 # Simulate already stopped

        self.manager.register_active_process("server1", mock_process)
        self.manager.stop_server("server1")
        mock_process.terminate.assert_not_called() # Should not be called if already stopped
        mock_process.send_signal.assert_not_called()
        self.assertNotIn("server1", self.manager._active_processes)

    def test_stop_server_not_found(self):
        self.assertFalse(self.manager.stop_server("nonexistent"))

    @patch.object(MCPProcessManager, 'stop_server')
    def test_stop_all_servers(self, mock_stop_server):
        mock_p1 = MagicMock(spec=subprocess.Popen)
        mock_p2 = MagicMock(spec=subprocess.Popen)
        self.manager.register_active_process("server1", mock_p1)
        self.manager.register_active_process("server2", mock_p2)

        self.manager.stop_all_servers(timeout_seconds=7) # Test with a different timeout

        # Check if stop_server was called for each registered server
        calls = [call("server1", 7), call("server2", 7)]
        mock_stop_server.assert_has_calls(calls, any_order=True)
        self.assertEqual(mock_stop_server.call_count, 2)

if __name__ == '__main__':
    unittest.main()
