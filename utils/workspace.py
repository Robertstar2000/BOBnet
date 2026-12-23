from contextlib import contextmanager, closing
import streamlit as st
from utils import cognition, memory_store as store


@contextmanager
def workspace():
    project = st.session_state["project"].strip()
    with closing(store.connect()) as db:
        cognition.scan(db, project)
        yield db, project, store.history(db, project)


def choose(rows, key):
    if not rows:
        st.info("Start with Goals, then review the draft in Skills.")
        return None
    options = {r["id"]: r for r in rows}
    selected = st.selectbox("Saved revision", list(options), key=key,
                            format_func=lambda i: f"#{i} · {options[i]['data']['goal'][:60]}")
    return options[selected]


def display(row):
    data = row["data"]
    st.caption(f"BOBnet · {data['model']} · {row['created']} UTC · {row['verdict'] or 'Awaiting review'}")
    if row["outdated"]:
        st.warning("Source changed. Prepare a new revision before adoption or export.")
    st.text(data["answer"])
    for name, passed in data["checks"].items():
        st.text(("PASS   " if passed else "FAIL   ") + name)
    st.caption("Checks cover arithmetic and text presence. A human must assess the evidence and acceptance test.")
    with st.expander("Inputs and prior lessons"):
        st.json(data)
