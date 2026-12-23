"""Public, read-only context. Importing this module starts no agents or services."""

AGENTS = {
    "Goals": (
        "agents/goals_agent.py",
        "Prepare an approved learning objective or task, measurable acceptance test, impact review and optional wiki citation with ranked lessons.",
        "Use a consistent unit for the budget.",
    ),
    "Knowledge review": (
        "agents/cognitive_agent.py",
        "Schedule scans for evidence gaps and conflicts. Review objectives and record resolutions.",
        "Compare units and scope before accepting a source.",
    ),
    "Wiki and graph": (
        "agents/wiki_agent.py",
        "Search SQLite pages, edit versions and trace links between decisions, ratings and runs.",
        "Follow historical references before reusing a source.",
    ),
    "Ethics": (
        "agents/ethics_agent.py",
        "Shows impact and provides the required human review controls in Skills.",
        "Review rights, affected people and risks.",
    ),
    "Skills": (
        "agents/skills_agent.py",
        "Validate approved objectives and inspect budget options, then run locally or request a model draft.",
        "Inspect arithmetic separately from the proposed answer.",
    ),
    "Personality": (
        "agents/personality_agent.py",
        "Displays BOBnet drafting instructions.",
        "Review the output for assumptions and uncertainty.",
    ),
    "Self Improvement": (
        "agents/self_improvement_agent.py",
        "Rate lessons, compare revisions, record decisions and search project memory.",
        "Adopt supported lessons only. Withdraw obsolete guidance.",
    ),
    "Replication": (
        "agents/replication_agent.py",
        "Preview and download one adopted draft as JSON.",
        "Check the contents for private information before sharing.",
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
