# BOBnet Core v2 - MCP Edition

BOBnet Core v2 is a Streamlit-based application that interfaces with Google's Gemini language model and external tools managed via the Model Context Protocol (MCP). It allows users to interact with Gemini, which can leverage these external tools (like web search or page content retrieval) to answer queries and perform tasks.

## Architecture

-   **`main_app.py`**: The main Streamlit application. It handles the user interface, chat logic, and orchestrates the MCP client and server management.
-   **`utils/mcp_client.py`**: Contains `MCPClient`, responsible for communicating with the Gemini API and interacting with external MCP tool servers. It translates Gemini's tool requests into MCP calls and processes responses.
-   **`utils/mcp_server_manager.py`**: Contains `MCPProcessManager`, responsible for managing the lifecycle (configurations, starting - via client, stopping, status) of external MCP tool server subprocesses.
-   **`scripts/`**: Contains MCP server implementations.
    -   `scripts/puppeteer_mcp_server.py`: An MCP server providing web page interaction tools (navigate, screenshot) using Playwright (a Puppeteer alternative).
-   **External MCP Servers**: The application is designed to also connect to other MCP-compliant servers, such as the Brave Search server (`@modelcontextprotocol/server-brave-search`) which can be run using `npx`.

## Features

-   Chat interface powered by Google Gemini.
-   Integration with external tools via MCP:
    -   Brave Search (via `npx @modelcontextprotocol/server-brave-search`).
    -   Webpage interaction using Playwright (via `scripts/puppeteer_mcp_server.py`).
-   Management of external tool server processes.
-   Detailed logging of LLM thoughts and tool interactions in the chat.
-   Sidebar for system status (API keys, server statuses) and server control.

## Setup and Installation

### 1. Environment Variables

Create a `.env` file in the root of the project directory with the following environment variables:

```env
GEMINI_API_KEY="YOUR_GEMINI_API_KEY"
BRAVE_SEARCH_API_KEY="YOUR_BRAVE_SEARCH_API_KEY"
```

-   `GEMINI_API_KEY`: Your API key for Google Gemini.
-   `BRAVE_SEARCH_API_KEY`: Your API key for the Brave Search API (used by the Brave Search MCP server).

### 2. Python Environment

It is recommended to use a virtual environment (e.g., `venv` or `conda`).

```bash
# Create a virtual environment (optional but recommended)
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install Python dependencies
pip install -r requirements.txt
```

### 3. Playwright Setup

The Puppeteer MCP server (`scripts/puppeteer_mcp_server.py`) uses Playwright, which requires browser binaries to be installed. After installing Python dependencies, run:

```bash
playwright install chromium
```
You can install other browsers like `firefox` or `webkit` if needed, but `chromium` is commonly used.

## Running the Application

Once the setup is complete, you can run the Streamlit application:

```bash
streamlit run main_app.py
```

The application will open in your web browser. It will automatically attempt to start and connect to the configured MCP tool servers (Brave Search via `npx` and the Playwright server via `python`). Their status will be displayed in the sidebar.

## Development Notes

-   The application uses `asyncio` for managing connections to MCP servers and querying the Gemini API.
-   MCP server processes are launched by the `MCPClient` (via `mcp.client.stdio.stdio_client`) and tracked by `MCPProcessManager`.
-   The "Shutdown All Tool Servers" button in the sidebar attempts to gracefully stop all managed MCP server processes.
-   Log verbosity from `MCPClient` is designed to be directly rendered as markdown in the chat, showing thoughts, tool calls, and results.
```
