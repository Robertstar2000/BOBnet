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

## End-to-End (E2E) Testing

The project includes an end-to-end test suite using Pytest and Playwright to verify key application flows.

### Prerequisites for E2E Tests

Before running the E2E tests, ensure you have:

1.  **All Python dependencies installed:**
    ```bash
    pip install -r requirements.txt
    ```
    This includes `pytest` and `pytest-playwright`.

2.  **Playwright browsers installed:**
    The tests primarily use Chromium. Install it via:
    ```bash
    playwright install chromium
    ```
    (Alternatively, `playwright install` will install default browsers).

3.  **Node.js and `npx`:**
    Required for the Brave Search MCP server. Ensure Node.js is installed and `npx` is available in your system's PATH.

4.  **`.env` File:**
    A valid `.env` file must be present at the root of the project, containing:
    ```
    GEMINI_API_KEY=your_gemini_api_key_here
    BRAVE_SEARCH_API_KEY=your_brave_search_api_key_here
    ```

5.  **Free Ports:** Ensure that the default port for Streamlit (8501) and any ports implicitly used by the MCP servers are free.

### Running the E2E Tests

To run the E2E tests, navigate to the project root directory in your terminal and execute:

```bash
pytest tests/test_e2e_bobnet.py
```

Alternatively, if your tests are structured for discovery, you might be able to run all tests (including unit tests) with:

```bash
pytest
```

The E2E tests will:
*   Automatically start the Streamlit application.
*   Automatically start the Brave Search MCP server (via `npx`).
*   Automatically start the Puppeteer MCP server (`scripts/puppeteer_mcp_server.py`).
*   Interact with the application's UI using a headless browser.
*   Automatically stop all started processes after the tests complete.

Please be patient as these tests involve multiple process initializations and UI interactions, so they may take a few minutes to run. You will see output from Pytest indicating the status of each test.
