
import streamlit as st
import asyncio
from utils import logger, memory_store

async def run():
    st.header("Self-Improvement Agent")
    await asyncio.sleep(0.1)
    feedback = "Reflection: Ethics agent confirms strong alignment with Bob's core values."
    logger.log(feedback)
    memory_store.store_memory(feedback, {"type": "reflection"})
    st.success("Reflection recorded to persistent memory.")

    st.subheader("Search Past Reflections")
    query = st.text_input("Search memory:")
    if query:
        results = memory_store.search_memory(query)
        for doc in results['documents'][0]:
            st.write("- ", doc)
