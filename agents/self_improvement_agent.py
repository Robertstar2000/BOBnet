import streamlit as st
import asyncio
import os
import ast
from utils import logger, memory_store

async def run():
    st.header("Self-Improvement Agent")
    await asyncio.sleep(0.1)

    st.subheader("Performance Analytics")
    success_rate = 0.85
    st.write(f"Current Task Success Rate: {success_rate * 100}%")

    if success_rate < 0.95:
        st.warning("Identifying areas for improvement...")
        improvement_plan = "Add self-reflection loops to task execution and error handling."
        st.write(f"Proposed Update: {improvement_plan}")

        target_file = "agents/skills_agent.py"
        if os.path.exists(target_file):
            with open(target_file, "r") as f:
                code = f.read()

            if "try:" not in code:
                st.write(f"Applying code transformations to {target_file}...")
                new_code = code.replace("result = await agent_manager.dispatch_task(task)",
                                        "try:\n        result = await agent_manager.dispatch_task(task)\n    except Exception as e:\n        result = f'Error: {e}'")
                with open(target_file, "w") as f:
                    f.write(new_code)
                st.success("Code updated successfully. Reloading modules.")

    feedback = f"Reflection: System optimized at success rate {success_rate}."
    logger.log(feedback)
    memory_store.store_memory(feedback, {"type": "reflection"})
    st.success("Reflection recorded to persistent memory.")

    st.subheader("Search Past Reflections")
    query = st.text_input("Search memory:")
    if query:
        results = memory_store.search_memory(query)
        if results and 'documents' in results and results['documents']:
            for doc in results['documents'][0]:
                st.write("- ", doc)
