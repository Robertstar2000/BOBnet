from mcp.server.fastmcp import FastMCP
from playwright.sync_api import sync_playwright
import base64
import os

# It's good practice to ensure any necessary environment variables
# for the server itself could be loaded, though this example doesn't use them.
# from dotenv import load_dotenv
# load_dotenv() # If puppeteer server needed its own .env

mcp_server = FastMCP("Puppeteer Server") # Renamed from mcp to mcp_server for clarity

@mcp_server.tool() # Decorator uses the new variable name
def puppeteer_navigate(url: str) -> str:
    """Navigates to a given URL and returns a success message."""
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(url)
        browser.close()
    return f"Successfully navigated to {url}"


@mcp_server.tool() # Decorator uses the new variable name
def puppeteer_screenshot(url: str, selector: str = None) -> str:
    """Takes a screenshot of a given URL. If a selector is provided, it captures only that element. Returns screenshot as base64 string."""
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(url)
        if selector:
            element = page.locator(selector)
            screenshot_bytes = element.screenshot()
        else:
            screenshot_bytes = page.screenshot()
        browser.close()
    return base64.b64encode(screenshot_bytes).decode("utf-8")


if __name__ == "__main__":
    print("Starting Puppeteer MCP Server on stdio...")
    # Ensure Playwright browsers are installed.
    # It's better to do this as a separate setup step by the user,
    # but one could add a check here.
    # For example:
    # try:
    #     with sync_playwright() as p:
    #         p.chromium.launch().close() # Quick check if browser is available
    # except Exception as e:
    #     print(f"Playwright chromium might not be installed. Please run 'playwright install chromium'. Error: {e}")
    #     # os._exit(1) # Exit if browser is missing

    mcp_server.run(transport="stdio") # Method call uses the new variable name
