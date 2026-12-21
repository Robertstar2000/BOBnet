"""Public, read-only context. Importing this module starts no agents or services."""

AGENTS = {
    "Goals": (
        "agents/goals_agent.py",
        "Displays the mission to support sentient wellbeing via ethical AI tools.",
        "For a new task, record the objective, constraints, owner and acceptance test.",
    ),
    "Ethics": (
        "agents/ethics_agent.py",
        "Displays Integrity, Empathy, Responsibility and Justice. PASSED is fixed text.",
        "Identify affected people, risks and required permission before taking action.",
    ),
    "Skills": (
        "agents/skills_agent.py",
        "Sends generate_code to a simulated dispatcher. It returns text without generating code.",
        "Specify the tool, expected artifact and an independent way to check the result.",
    ),
    "Personality": (
        "agents/personality_agent.py",
        "Displays a fixed description of a reflective, associative persona.",
        "Use plain language, acknowledge uncertainty and separate observations from proposals.",
    ),
    "Self Improvement": (
        "agents/self_improvement_agent.py",
        "Opening this view can rewrite skills_agent.py, append a log and store a reflection in ChromaDB memory. The 85% value is hard-coded.",
        "Review the diff and rerun a fixed test case. Record measured results and keep a rollback point.",
    ),
    "Replication": (
        "agents/replication_agent.py",
        "Checks two source phrases. Spawn Replica replaces replica_instance/ with a local copy and writes a manifest. No container starts.",
        "Use a clean disposable checkout. Inspect the copy for credentials, Git history and private files before sharing.",
    ),
}


def find_agents(query=""):
    """Match all search terms across names, source paths, behavior and guidance."""
    terms = query.casefold().split()
    for name, fields in AGENTS.items():
        text = " ".join((name, *fields)).casefold()
        if all(term in text for term in terms):
            yield (name, *fields)


def render_context(st):
    st.header("Project context")
    st.write("Read about an agent without running it. Suggested practices describe future work.")
    query = st.text_input("Search agents, files or behavior")
    rows = list(find_agents(query))
    if not rows:
        st.info("No matches. Try memory, replica or goals.")
    for name, path, behavior, guidance in rows:
        st.subheader(name)
        st.caption(path)
        st.write(behavior)
        st.markdown("**Suggested practice**")
        st.write(guidance)
    st.caption("See docs/context.md for the memory lifecycle, evaluation limits and a worked example.")
