from utils import cognition
import streamlit as st
from agents.ethics_agent import review
from utils import agent_manager as manager, memory_store as store
from utils.learning import guidance
from utils.workspace import workspace, display, choose


async def run():
    st.header("2 · Run and verify")
    with workspace() as (db, project, rows):
        pending = st.session_state.get("pending")
        if pending and pending[0] == project:
            _, parent, context, required = pending
            st.write("Prepared snapshot · return to Goals and prepare again to change it.")
            st.subheader("Suggested checks")
            for step in guidance(context):
                st.text(step)
            for m in context["memory"]:
                st.text(f"R{m['run']} · {m['lesson']}")
                st.caption(f"Words in common: {', '.join(m['matched']) or 'none'} · "
                           f"Wiki distance: {m['hops'] if m['hops'] is not None else 'unlinked'} · "
                           f"Helpful: {m['helpful']} · Unhelpful: {m['unhelpful']}")
            st.json(dict(context, guidance=guidance(context)))
            st.text("Local term checks · " + (required or "None"))
            online = st.checkbox("Use OpenAI for this draft")
            with st.form("approval-" + str(online), clear_on_submit=True):
                allowed, consent = review(context, online)
                submitted = st.form_submit_button("Run and save revision")
            if submitted:
                try:
                    with st.spinner("Checking the brief and preparing the draft"):
                        cognition.validate(db, project, context)
                        store.validate_page(db, project, context.get("page"))
                        if context["memory"] != store.recall(db, project, context["goal"], context.get("page")):
                            raise ValueError("Memory changed. Prepare the task again.")
                        result = manager.run(context, required, allowed, online, consent)
                        ident = store.save(db, project, parent, result)
                except ValueError as error:
                    st.error(str(error))
                    return
                del st.session_state.pending
                st.session_state["inspect"] = ident
                st.rerun()
        row = choose(rows, "inspect")
        if row:
            display(row)
            st.info("Continue to Self Improvement to record feedback or adopt a lesson.")
