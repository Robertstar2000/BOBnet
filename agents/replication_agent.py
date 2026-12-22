import json
import streamlit as st
from utils.workspace import workspace, choose


def package(row):
    data = row["data"]
    return {"format": "BOBnet-2", "revision": row["id"], "parent": row["parent"],
            "decision": row["verdict"], "goal": data["goal"], "draft": data["answer"],
            "checks": data["checks"], "model": data["model"]}


async def run():
    st.header("4 · Export a reviewed draft")
    with workspace() as (_, project, rows):
        row = choose([r for r in rows if r["verdict"] == "Adopt" and not r["outdated"]], "export")
        if row:
            record = package(row)
            st.json(record)
            if st.checkbox("I inspected the entire draft for private data and approve this download.", key=f"release-{row['id']}-{row['seq']}"):
                st.download_button("Download JSON", json.dumps(record, indent=2),
                                   f"bobnet-{row['id']}.json", "application/json")
