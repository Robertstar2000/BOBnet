from utils import wiki, cognition
import streamlit as st
from utils.workspace import workspace
from utils import agent_manager as manager, memory_store as store


async def run():
    st.header("1 · Define the goal")
    st.write("Support sentient wellbeing through ethical AI tools. Start a task or revise an earlier result.")
    with workspace() as (db, project, rows):
        by_id = {r["id"]: r for r in rows}
        parent = st.selectbox("Starting point", [None, *by_id],
                              format_func=lambda i: "New task" if i is None else f"#{i} · {by_id[i]['data']['goal'][:60]}")
        row = by_id.get(parent, {})
        old = row.get("data", {})
        feedback = row["note"] if row.get("verdict") == "Revise" else ""
        if feedback:
            st.text("Reviewer guidance · " + feedback)
        approved = {i:r for i,r in cognition.queue(db,project,True).items()
                    if r["action"] == "Approve"}
        objective = old.get("objective", {}).get("id")
        if objective and objective not in approved:
            st.warning("This task needs renewed approval. Review the objective or start a new task.")
            return
        if not parent and approved:
            objective = st.selectbox("Approved learning objective", [None,*approved],
                format_func=lambda i: f"Q{i} · {approved[i]['goal']}" if i else "Start manually")
        if objective:
            entry = approved[objective]
            st.json(entry["evidence"])
            st.text(entry["rationale"])
            if parent:
                st.caption(f"Revision of Q{objective} under current approval V{entry['version']}")
            else:
                old = dict(goal=entry["goal"][:2500], test=entry["test"])
        sample = not objective and not parent and st.checkbox("Try an example with a 10 kg budget")
        if sample:
            old = dict(goal="Check the fixture mass budget", test="Total mass at most 10 kg",
                       source="Example estimates in kg, unverified", impact="Engineer reviews before fabrication",
                       items="6, 5", limit="10", required="kg")
        def field(label, name):
            return st.text_area(label, old.get(name, ""), max_chars=2500,
                                key=str((project, parent, sample, objective, name))).strip()
        goal = field("Goal", "goal")
        test = field("Observable acceptance test", "test")
        source = field("Evidence, source and units", "source")
        impact = field("Who is affected, risks and required permission", "impact")
        with st.expander("Optional automatic checks", expanded=bool(old.get("items"))):
            items = field("Quantities in the same unit, separated by commas", "items")
            limit = field("Maximum total", "limit")
            required = field("Required draft terms, separated by commas", "required")
        pages = {r["id"]: r for r in wiki.search(db, project)}
        citation = st.selectbox("Optional wiki source", [None, *pages], format_func=lambda i: pages[i]["title"] if i else "None")
        if st.button("Prepare for review", type="primary"):
            try:
                context = manager.prepare(goal, test, source, impact, items, limit,
                                          store.recall(db, project, goal, pages.get(citation)), feedback)
            except ValueError as error:
                st.error(str(error))
                return
            context["page"] = pages.get(citation)
            if objective:
                context["objective"] = {"id":objective, "version":entry["version"]}
            st.session_state.pending = (project, parent, context, required)
            st.success("Snapshot ready. Open Skills to review, run and save.")
