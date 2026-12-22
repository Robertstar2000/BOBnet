import streamlit as st
from utils.workspace import workspace, display, choose
from utils.memory_store import review


async def run():
    st.header("3 · Review and learn")
    with workspace() as (db, project, rows):
        passed = sum(all(r["data"]["checks"].values()) for r in rows)
        st.metric("Revisions passing all configured checks", f"{passed} / {len(rows)}")
        row = choose(rows, "evaluate")
        if not row:
            return
        display(row)
        if row["parent"]:
            prior = next(r for r in rows if r["id"] == row["parent"])
            with st.expander("Compare with parent #" + str(prior["id"])):
                display(prior)
        st.caption("Adopt makes the review note searchable for future tasks. Withdraw removes it from future recall. Existing records remain.")
        with st.form("decision-" + str(row["id"]), clear_on_submit=True):
            verdict = st.radio("Decision", ["Revise", "Adopt", "Withdraw"])
            reviewer = st.text_input("Reviewer", max_chars=100)
            note = st.text_area("Evidence, correction or lesson", max_chars=1500)
            if st.form_submit_button("Record decision"):
                try:
                    review(db, project, row["id"], verdict, note, reviewer)
                    st.rerun()
                except ValueError as error:
                    st.error(str(error))
        st.write("Decision history")
        for event in db.execute("SELECT * FROM reviews WHERE run=? ORDER BY seq DESC", (row["id"],)):
            st.text(f"{event['created']} · {event['reviewer']} · {event['verdict']}\n{event['note']}")
        st.write("Project memory and revision links")
        query = st.text_input("Search history")
        for r in rows:
            data = r["data"]
            if query.casefold() in " ".join([data["goal"], data["source"], r["note"] or ""]).casefold():
                refs = [m["run"] for m in data["memory"]]
                st.text(f"#{r['id']} · {data['goal']} · parent {r['parent']} · lessons {refs} · {r['verdict'] or 'pending'}")
