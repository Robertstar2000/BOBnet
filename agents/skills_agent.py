
import streamlit as st
import asyncio
from utils import agent_manager

async def run():
    st.header("Skills Agent")
    await asyncio.sleep(0.1)
    task = "generate_code"
    result = await agent_manager.dispatch_task(task)
    st.write(f"Dispatched Task: {task}")
    st.success(f"Result: {result}")
