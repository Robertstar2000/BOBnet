
import streamlit as st
from agents import goals_agent, ethics_agent, skills_agent, personality_agent, self_improvement_agent, replication_agent, wiki_agent, cognitive_agent
import asyncio
from utils.project_context import render_context

st.set_page_config(page_title="BOBnet 2.2", layout="wide")
st.title("BOBnet 2.2")

tabs = {
    "Goals": goals_agent.run,
    "Knowledge review": cognitive_agent.run,
    "Wiki and graph": wiki_agent.run,
    "Ethics": ethics_agent.run,
    "Skills": skills_agent.run,
    "Personality": personality_agent.run,
    "Self Improvement": self_improvement_agent.run,
    "Replication": replication_agent.run
}

st.sidebar.text_input("Project", value="Default", key="project", max_chars=100)
st.caption("Goals → Skills → Self Improvement → Replication   ·   Local single-user workspace")
selection = st.sidebar.radio("Choose Agent", [*tabs, "Project context"])

async def main():
    if not st.session_state["project"].strip():
        st.warning("Enter a project name.")
        return
    if selection == "Project context":
        render_context(st)
    else:
        await tabs[selection]()

asyncio.run(main())
