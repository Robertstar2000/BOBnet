
import asyncio

async def dispatch_task(task):
    await asyncio.sleep(0.2)
    return f"Task '{task}' executed."
