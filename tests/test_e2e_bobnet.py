import pytest
from playwright.sync_api import Page, expect
import subprocess
import time
import os
import sys
from dotenv import load_dotenv

# Determine project root (assuming tests/ is one level down from project root)
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS_DIR = os.path.join(PROJECT_ROOT, "scripts")
MAIN_APP_PATH = os.path.join(PROJECT_ROOT, "main_app.py")
PUPPETEER_SERVER_PATH = os.path.join(SCRIPTS_DIR, "puppeteer_mcp_server.py")

# Load .env file from project root to make API keys available to subprocesses
dotenv_path = os.path.join(PROJECT_ROOT, '.env')
if os.path.exists(dotenv_path):
    load_dotenv(dotenv_path=dotenv_path, override=True)
    print(f"E2E Test: Loaded .env from {dotenv_path}")
else:
    print(f"E2E Test: .env file not found at {dotenv_path}. Subprocesses might fail if API keys are needed directly by them and not already in env.")

STREAMLIT_BASE_URL = "http://localhost:8501"
SERVER_STARTUP_TIMEOUT = 25  # Increased slightly for all servers + app
PLAYWRIGHT_TIMEOUT = 20000 # 20 seconds for most Playwright actions, LLM calls might need more

@pytest.fixture(scope="session")
def brave_search_mcp_server():
    """Starts and stops the Brave Search MCP server (npx)."""
    env = os.environ.copy()
    if not env.get("BRAVE_SEARCH_API_KEY"):
        print("E2E Fixture Warning: BRAVE_SEARCH_API_KEY not found in environment for Brave MCP server fixture.")
        # Not skipping, server might have internal fallbacks or tests will fail clearly.

    command = ["npx", "-y", "@modelcontextprotocol/server-brave-search"]
    print(f"\nE2E Fixture: Starting Brave Search MCP server: {' '.join(command)}")
    process = subprocess.Popen(command, cwd=PROJECT_ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    time.sleep(7) # Increased sleep for npx install and server start

    if process.poll() is not None:
        stdout, stderr = process.communicate()
        print(f"E2E Fixture ERROR: Brave Search MCP server failed to start or exited early (code {process.poll()}).")
        print(f"Brave Server STDOUT: {stdout.decode(errors='ignore')}")
        print(f"Brave Server STDERR: {stderr.decode(errors='ignore')}")
        # pytest.fail("Brave Search MCP server could not start.", pytrace=False) # Fail test session if critical
        yield None # Indicate failure
    else:
        print(f"E2E Fixture: Brave Search MCP server started (PID: {process.pid}).")
        yield process

    if process.poll() is None: # If it was started successfully
        print(f"E2E Fixture: Stopping Brave Search MCP server (PID: {process.pid})...")
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            print(f"E2E Fixture: Brave Search MCP server (PID: {process.pid}) did not terminate, killing.")
            process.kill()
        print("E2E Fixture: Brave Search MCP server stopped.")


@pytest.fixture(scope="session")
def puppeteer_mcp_server():
    """Starts and stops the Puppeteer MCP server (python script)."""
    command = [sys.executable, PUPPETEER_SERVER_PATH]
    print(f"\nE2E Fixture: Starting Puppeteer MCP server: {' '.join(command)}")
    process = subprocess.Popen(command, cwd=SCRIPTS_DIR, env=os.environ.copy(), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    time.sleep(7) # Increased sleep

    if process.poll() is not None:
        stdout, stderr = process.communicate()
        print(f"E2E Fixture ERROR: Puppeteer MCP server failed to start or exited early (code {process.poll()}).")
        print(f"Puppeteer Server STDOUT: {stdout.decode(errors='ignore')}")
        print(f"Puppeteer Server STDERR: {stderr.decode(errors='ignore')}")
        # pytest.fail("Puppeteer MCP server could not start.", pytrace=False)
        yield None # Indicate failure
    else:
        print(f"E2E Fixture: Puppeteer MCP server started (PID: {process.pid}).")
        yield process

    if process.poll() is None:
        print(f"E2E Fixture: Stopping Puppeteer MCP server (PID: {process.pid})...")
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            print(f"E2E Fixture: Puppeteer MCP server (PID: {process.pid}) did not terminate, killing.")
            process.kill()
        print("E2E Fixture: Puppeteer MCP server stopped.")


@pytest.fixture(scope="session")
def streamlit_app(brave_search_mcp_server, puppeteer_mcp_server):
    """Starts and stops the Streamlit application. Depends on MCP servers."""
    if brave_search_mcp_server is None or puppeteer_mcp_server is None:
        pytest.fail("One or more MCP servers failed to start. Aborting Streamlit app fixture.", pytrace=False)

    command = ["streamlit", "run", MAIN_APP_PATH, "--server.headless", "true", "--server.port", "8501"]
    print(f"\nE2E Fixture: Starting Streamlit app: {' '.join(command)}")
    process = subprocess.Popen(command, cwd=PROJECT_ROOT, env=os.environ.copy(), stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    app_ready = False
    start_time = time.time()
    print("E2E Fixture: Waiting for Streamlit app to become accessible...")
    while time.time() - start_time < SERVER_STARTUP_TIMEOUT:
        # A more robust check would be to try fetching STREAMLIT_BASE_URL
        # For now, check for typical Streamlit startup messages in stderr
        # This is fragile and depends on Streamlit's log output.
        line = process.stderr.readline().decode(errors='ignore')
        if "You can now view your Streamlit app in your browser." in line:
            print("E2E Fixture: Streamlit app ready message found.")
            app_ready = True
            break
        if not line and process.poll() is not None: # Process died
            print("E2E Fixture ERROR: Streamlit app process died during startup.")
            break
        time.sleep(0.2) # Poll stderr

    if not app_ready:
        stdout, stderr = process.communicate()
        print(f"E2E Fixture ERROR: Streamlit app failed to confirm readiness within {SERVER_STARTUP_TIMEOUT}s.")
        print(f"Streamlit App STDOUT: {stdout.decode(errors='ignore')}")
        print(f"Streamlit App STDERR: {stderr.decode(errors='ignore')}")
        process.terminate()
        process.kill() # Ensure it's gone
        pytest.fail(f"Streamlit app failed to start at {STREAMLIT_BASE_URL} within {SERVER_STARTUP_TIMEOUT}s.", pytrace=False)

    print(f"E2E Fixture: Streamlit app started (PID: {process.pid}). MCP Servers should be running.")
    yield process

    print(f"E2E Fixture: Stopping Streamlit app (PID: {process.pid})...")
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        print(f"E2E Fixture: Streamlit app (PID: {process.pid}) did not terminate, killing.")
        process.kill()
    print("E2E Fixture: Streamlit app stopped.")


def test_app_loads_and_basic_chat(page: Page, streamlit_app):
    page.goto(STREAMLIT_BASE_URL, timeout=SERVER_STARTUP_TIMEOUT * 1000)
    page.set_default_timeout(PLAYWRIGHT_TIMEOUT)

    expect(page).to_have_title("BOBnet Core v2 - MCP Edition", timeout=10000)

    chat_tab_button = page.get_by_role("tab", name="💬 Chat with Bob (MCP)")
    expect(chat_tab_button).to_be_visible()

    chat_input_locator = page.locator('div[data-testid="stChatInput"] textarea')
    expect(chat_input_locator).to_be_visible()

    chat_input_locator.fill("Hello Bob!")
    chat_input_locator.press("Enter")

    assistant_response_locator = page.locator('div[data-testid="stChatMessage"][role="assistant"]').last
    expect(assistant_response_locator).to_be_visible(timeout=35000)
    expect(assistant_response_locator).to_contain_text("Hello", timeout=15000)


def test_brave_search_via_chat(page: Page, streamlit_app):
    page.goto(STREAMLIT_BASE_URL, timeout=SERVER_STARTUP_TIMEOUT * 1000)
    page.set_default_timeout(PLAYWRIGHT_TIMEOUT)

    chat_input_locator = page.locator('div[data-testid="stChatInput"] textarea')
    chat_input_locator.fill("What is Playwright testing?")
    chat_input_locator.press("Enter")

    assistant_response_locator = page.locator('div[data-testid="stChatMessage"][role="assistant"]').last
    expect(assistant_response_locator).to_be_visible(timeout=45000)

    expect(assistant_response_locator).to_contain_text("**Gemini Thought:** Decided to use tool `brave_web_search`", timeout=15000)
    expect(assistant_response_locator).to_contain_text("**Executing Tool:** Calling `brave_web_search`", timeout=15000)
    expect(assistant_response_locator).to_contain_text("Tool `brave_web_search` Result:", timeout=15000)
    expect(assistant_response_locator).to_contain_text("**Gemini Final Answer:**", timeout=15000)
    # Check for content related to Playwright in the final answer part (more specific based on actual Gemini output)
    # For now, just checking if "Playwright" is mentioned in the whole response.
    expect(assistant_response_locator).to_contain_text("Playwright", timeout=15000)


def test_agent_delegation_goals_to_skills(page: Page, streamlit_app):
    page.goto(STREAMLIT_BASE_URL, timeout=SERVER_STARTUP_TIMEOUT * 1000)
    page.set_default_timeout(PLAYWRIGHT_TIMEOUT)

    # 1. Goals Agent: Send task
    goals_tab_button = page.get_by_role("tab", name="🎯 Goals Agent Console")
    expect(goals_tab_button).to_be_visible()
    goals_tab_button.click()

    task_description_area = page.locator('textarea[key="goals_agent_task_desc_input_key"]')
    expect(task_description_area).to_be_visible()
    task_desc = "E2E Test: Find a brief summary of the Model Context Protocol."
    task_description_area.fill(task_desc)

    send_task_button = page.get_by_role("button", name="🚀 Send Task to Skills Agent")
    expect(send_task_button).to_be_visible()
    send_task_button.click()

    expect(page.locator("div[data-testid='stNotificationContentSuccess']")).to_contain_text("Task successfully sent to skills_agent. Task ID:", timeout=10000)

    # 2. Skills Agent: Process task
    skills_tab_button = page.get_by_role("tab", name="🛠️ Skills Agent Console")
    expect(skills_tab_button).to_be_visible()
    skills_tab_button.click()

    max_cycles_input = page.locator('input[aria-label="Max Processing Cycles:"]')
    expect(max_cycles_input).to_be_visible()
    max_cycles_input.fill("10") # Allow more cycles for task pickup

    start_button = page.get_by_role("button", name="▶️ Start Continuous Processing")
    expect(start_button).to_be_visible()
    start_button.click()

    # Wait for skills agent to indicate it processed the task or stopped
    # Looking for "Task ... completed" or "Status: **Stopped**"
    # This requires the log container to be identifiable. Assume it's the main part of the tab.
    # The skills_agent_feedback_container is just st.container, no specific testid.
    # We'll wait for a success message from the agent's UI feedback.
    expect(page.locator("text=/Task .* completed./i").or_(page.locator("text=/Status: \\*\\*Stopped\\*\\*/"))).to_be_visible(timeout=120000) # 2 mins for task processing

    # Check the log container in skills agent for evidence of processing
    # This is hard without a specific selector for the container.
    # For now, we assume the success message above is enough.
    # If we could identify the container:
    # skills_agent_log_container = page.locator("div[data-testid='skills_agent_log_output_area']") # Hypothetical
    # expect(skills_agent_log_container).to_contain_text("`brave_web_search`", timeout=20000)


    # 3. Goals Agent: Check completed task
    goals_tab_button.click()

    refresh_button = page.get_by_role("button", name="🔄 Refresh Status")
    expect(refresh_button).to_be_visible()
    refresh_button.click()
    time.sleep(1) # Allow state to update after refresh click
    refresh_button.click() # Click again to ensure state re-evaluates with fetched data

    expect(page.locator("text=/Status: Complete/")).to_be_visible(timeout=15000)

    # Check within the response display area in Goals Agent tab
    # The response is inside a st.container(height=400, border=True) then st.markdown
    # This selector will be very generic.
    response_area_locator = page.locator("text=/Response from Skills Agent:/").locator("xpath=following-sibling::div//div[contains(@data-testid, 'stMarkdownContainer')]").first
    expect(response_area_locator).to_contain_text("Model Context Protocol", timeout=20000)
    expect(response_area_locator).to_contain_text("**Gemini Final Answer:**", timeout=15000)

    # Stop skills agent processing if it didn't stop by itself
    skills_tab_button.click()
    stop_button = page.get_by_role("button", name="⏹️ Stop Continuous Processing")
    if stop_button.is_enabled():
        stop_button.click()
        expect(page.locator("text=/Status: \\*\\*Stopped\\*\\*/")).to_be_visible(timeout=10000)
