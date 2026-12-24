import sqlite3
from datetime import datetime, timezone
import streamlit as st
from utils import cognition as loop
from utils.workspace import workspace


def stamp(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


async def run():
    st.header("Knowledge review")
    st.caption("Local scans propose work. Only you can approve a task or record a resolution.")
    with workspace() as (db, project, rows):
        actor = st.text_input("Reviewer or schedule owner", key="owner-"+project)
        clock = db.execute("SELECT * FROM review_clock WHERE project=?", (project,)).fetchone()
        hours = clock["hours"] if clock else 0
        st.write(f"Every {hours} hours · next due {stamp(clock['due'])}" if hours else "Periodic review is off.")
        retry = db.execute("SELECT * FROM review_retry WHERE project=?", (project,)).fetchone()
        if retry:
            st.warning(f"Scan failed {retry['attempts']} time(s) ({retry['error']}). "
                       f"Retry after {stamp(retry['retry_at'])}. Scan now to retry immediately.")
        with st.expander("Schedule local reviews"):
            st.write("Run python review_worker.py --watch for background checks. Without it the next workspace visit catches up.")
            choices = [0,1,6,24,168]
            interval = st.selectbox("Hours between scans", choices, index=choices.index(hours or 24),
                                    format_func=lambda i: str(i) if i else "Off")
            if st.button("Apply schedule", disabled=not actor.strip()):
                loop.schedule(db, project, interval, actor)
                st.rerun()
        st.caption("Use separate wiki lines for Variant: A, Require: fixture mass and Claim: fixture mass = 2 kg. Edit the same page to supersede it.")
        if st.button("Scan now", disabled=not actor.strip()):
            try:
                loop.scan(db, project, actor)
                st.rerun()
            except sqlite3.Error:
                st.error("Scan failed. Check the local journal and retry.")
        items = loop.queue(db, project, True)
        if not items:
            st.info("No current findings. Scan after adding or changing evidence.")
        for ident, item in items.items():
            status = item["action"] or "Pending"
            with st.expander(f"Q{ident} · {item['kind']} · {status} · {item['goal']}"):
                st.text(item["test"])
                st.json(item["evidence"])
                if item["rationale"]:
                    st.text(item["rationale"])
                if status == "Approve":
                    st.write("Select this objective in Goals to prepare a draft.")
                    for row in rows:
                        if row["data"].get("objective", {}).get("id") == ident:
                            st.text(f"R{row['id']} · {row['verdict'] or 'Awaiting review'}")
                if item["page"]:
                    st.write(f"Resolution recorded in wiki page P{item['page']}. Original sources are retained.")
                with st.form(f"ruling-{ident}-{item['version']}"):
                    actions = ["Reopen"] if status in ("Approve","Dismiss","Resolve") else ["Approve","Dismiss"]
                    if item["kind"] == "Conflict" and "Approve" in actions:
                        actions.append("Resolve")
                    action = st.selectbox("Decision", actions)
                    note = st.text_area("Rationale or reconciled value, controlling source and scope", max_chars=1500)
                    if st.form_submit_button("Record decision"):
                        try:
                            loop.decide(db,project,ident,item["version"],action,actor,note)
                            st.rerun()
                        except sqlite3.Error:
                            st.error("Decision could not be saved. Check the journal and retry.")
                        except ValueError as error:
                            st.error(str(error))
        with st.expander("Review history"):
            for log in db.execute("SELECT * FROM cycle_log WHERE project=? ORDER BY id DESC LIMIT 50",(project,)):
                st.text(f"{stamp(log['at'])} · {log['actor']} · {log['event']} · {log['count'] if log['count'] is not None else ''}")
            for r in db.execute("""SELECT r.*,o.evidence FROM rulings r JOIN objectives o ON r.objective=o.id
                                 WHERE project=? ORDER BY r.id DESC""",(project,)):
                st.text(f"{stamp(r['at'])} · Q{r['objective']} · {r['actor']} · {r['action']} · {r['rationale']}")
                st.json(r["evidence"])
