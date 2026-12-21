
import streamlit as st
from agents import goals_agent, ethics_agent, skills_agent, personality_agent, self_improvement_agent, replication_agent
import asyncio
from utils.project_context import render_context

st.set_page_config(page_title="BOBnet Core Agent System", layout="wide")
st.title("BOBnet Core Agent System")

tabs = {
    "Goals": goals_agent.run,
    "Ethics": ethics_agent.run,
    "Skills": skills_agent.run,
    "Personality": personality_agent.run,
    "Self Improvement": self_improvement_agent.run,
    "Replication": replication_agent.run
}

selection = st.sidebar.radio("Choose Agent", [*tabs, "Project context"])

async def main():
    if selection == "Project context":
        render_context(st)
    else:
        await tabs[selection]()

asyncio.run(main())
