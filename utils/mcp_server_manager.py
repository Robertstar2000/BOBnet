import subprocess
import os
import time
import signal
from typing import Dict, Optional, List

# Assuming ToolServerConfig is defined in mcp_client or will be moved to a shared location
# For now, let's try to import it. If circular dependency becomes an issue,
# ToolServerConfig might need its own file or be passed as dict.
try:
    from .mcp_client import ToolServerConfig
except ImportError:
    print("Warning: Could not import ToolServerConfig from mcp_client in mcp_server_manager. Define locally for now.")
    # Minimal definition for ToolServerConfig if import fails (e.g. during standalone dev)
    from dataclasses import dataclass
    @dataclass
    class ToolServerConfig:
        name: str
        command: str
        args: List[str]
        env: Optional[Dict[str, str]] = None
        working_directory: Optional[str] = None


class MCPProcessManager:
    def __init__(self):
        # Stores the configuration for each server
        self._server_configs: Dict[str, ToolServerConfig] = {}
        # Stores the running Popen objects for each server
        self._active_processes: Dict[str, subprocess.Popen] = {}

    def add_server_config(self, config: ToolServerConfig):
        """Adds or updates a server configuration."""
        if not config.name or not config.command:
            raise ValueError("ToolServerConfig must have a name and command.")
        self._server_configs[config.name] = config
        print(f"MCPProcessManager: Added/Updated config for server '{config.name}'.")

    def get_server_config(self, server_name: str) -> Optional[ToolServerConfig]:
        """Retrieves a server configuration."""
        return self._server_configs.get(server_name)

    def register_active_process(self, server_name: str, process: subprocess.Popen):
        """
        Registers an already started Popen process.
        This is called by MCPClient after stdio_client launches the process.
        """
        if server_name in self._active_processes:
            print(f"Warning: Process for server '{server_name}' already registered. Overwriting.")
            # Potentially stop the old one first if necessary
            # self.stop_server(server_name)
        self._active_processes[server_name] = process
        print(f"MCPProcessManager: Registered active process for server '{server_name}' (PID: {process.pid}).")

    def is_server_running(self, server_name: str) -> bool:
        """Checks if a server process is currently running."""
        process = self._active_processes.get(server_name)
        if process and process.poll() is None: # poll() is None if process is running
            return True
        # If process is in active_processes but poll() is not None, it means it terminated.
        if process and process.poll() is not None:
            print(f"MCPProcessManager: Server '{server_name}' (PID: {process.pid}) found terminated (exit code: {process.poll()}). Removing from active list.")
            if server_name in self._active_processes: # Check again in case of race condition though unlikely here
                del self._active_processes[server_name] # Clean up
        return False

    def stop_server(self, server_name: str, timeout_seconds: int = 5) -> bool:
        """Stops a managed server process."""
        process = self._active_processes.get(server_name)
        if process:
            if process.poll() is None: # Still running
                print(f"MCPProcessManager: Stopping server '{server_name}' (PID: {process.pid})...")
                # Try graceful termination first
                if os.name == 'nt': # Windows
                    # Sending CTRL_C_EVENT to a process group can be tricky.
                    # process.send_signal(signal.CTRL_C_EVENT) might not work as expected for child processes of cmd/npx.
                    # process.terminate() is often more reliable for direct child.
                    process.terminate()
                else: # POSIX
                    # process.send_signal(signal.SIGINT) # SIGINT
                    process.terminate() # SIGTERM is generally preferred over SIGINT for programmatic termination unless specific handling of SIGINT is expected.

                try:
                    process.wait(timeout=timeout_seconds)
                    print(f"MCPProcessManager: Server '{server_name}' (PID: {process.pid}) terminated with code {process.returncode}.")
                except subprocess.TimeoutExpired:
                    print(f"MCPProcessManager: Server '{server_name}' (PID: {process.pid}) did not terminate after {timeout_seconds}s. Forcing kill...")
                    process.kill()
                    process.wait() # Ensure it's killed
                    print(f"MCPProcessManager: Server '{server_name}' (PID: {process.pid}) killed.")
                except Exception as e: # Other errors during wait
                     print(f"MCPProcessManager: Error during server '{server_name}' shutdown: {e}. Forcing kill.")
                     process.kill()
                     process.wait()
            else:
                print(f"MCPProcessManager: Server '{server_name}' (PID: {process.pid}) was already stopped (exit code: {process.poll()}).")

            if server_name in self._active_processes: # Remove after stopping
                 del self._active_processes[server_name]
            return True
        else:
            print(f"MCPProcessManager: Server '{server_name}' not found or not active.")
            if server_name in self._active_processes: # Clean up if somehow it's in dict but process is None (should not happen)
                del self._active_processes[server_name]
            return False

    def stop_all_servers(self, timeout_seconds: int = 5):
        """Stops all managed server processes."""
        server_names = list(self._active_processes.keys()) # Avoid issues with dict changing size during iteration
        if not server_names:
            print("MCPProcessManager: No active servers to stop.")
            return

        print(f"MCPProcessManager: Stopping all ({len(server_names)}) active servers...")
        for server_name in server_names:
            self.stop_server(server_name, timeout_seconds)
        print("MCPProcessManager: All server stop commands issued.")
