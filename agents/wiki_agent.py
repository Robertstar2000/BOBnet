import streamlit as st
from utils import wiki
from utils.workspace import workspace


async def run():
    st.header("Wiki and graph")
    with workspace() as (db, project, _):
        current = {p["id"]: p for p in wiki.search(db, project)}
        query = st.text_input("Search current pages by title, source or text")
        for page in wiki.search(db, project, query):
            with st.expander(f"P{page['id']} · {page['title']}"):
                st.text(page["body"])
                st.text(f"Source · {page['source']}\n{page['author']} · {page['created']} UTC")
                for link in db.execute("SELECT dst FROM links WHERE src=?", (page["id"],)):
                    target = link["dst"]
                    st.text(f"→ P{target} · " + (current[target]["title"] if target in current else "Historical version"))
        st.subheader("Write or revise a page")
        st.caption("Optional lines apply to the whole page. Use one Variant: A and one Revision: 2. "
                   "Use Require: mass to track a missing property and Claim: mass = 2 kg to supply it. "
                   "Use Edit to replace the existing page.")
        latest = {r["id"]: r for r in db.execute("""SELECT * FROM pages WHERE id IN
            (SELECT max(id) FROM pages WHERE project=? AND origin IS NULL AND title NOT IN (SELECT title FROM pages JOIN rulings ON pages.id=rulings.page WHERE pages.project=?) GROUP BY title)""", (project,project))}
        prev = st.selectbox("Edit", [None, *latest], format_func=lambda i: "New page" if not i else latest[i]["title"])
        old = latest.get(prev, {})
        versions = list(db.execute("SELECT * FROM pages WHERE project=? AND title=? ORDER BY id DESC",
                                   (project, old.get("title"))))
        template = st.selectbox("Start from version", [r["id"] for r in versions] or [None])
        base = dict(next((r for r in versions if r["id"] == template), {}))
        existing = [r["dst"] for r in db.execute("SELECT dst FROM links WHERE src=?", (template,))
                    if r["dst"] in current and r["dst"] != prev]
        with st.form(f"page-{project}-{prev}-{template}", clear_on_submit=True):
            title = st.text_input("Title", base.get("title", ""), disabled=bool(prev), max_chars=150)
            body = st.text_area("Page text", base.get("body", ""), max_chars=5000)
            source = st.text_input("Source or reference", base.get("source", ""), max_chars=500)
            author = st.text_input("Author", max_chars=100)
            targets = st.multiselect("Link to pages", [i for i in current if i != prev], default=existing,
                                     format_func=lambda i: current[i]["title"])
            archive = st.checkbox("Archive this page", disabled=not prev)
            if st.form_submit_button("Save new version"):
                try:
                    wiki.write(db, project, title, body, source, author, targets, prev, archive)
                    st.rerun()
                except ValueError as error:
                    st.error(str(error))
        st.subheader("Evidence graph")
        st.caption("R = run, D = decision, P = page, V = objective ruling. Historical and withdrawn records remain visible.")
        nodes = {r["node"]: r["label"] for r in db.execute("SELECT * FROM nodes WHERE project=?", (project,))}
        if not nodes:
            return
        focus = st.selectbox("Trace from", list(nodes), format_func=lambda n: n + " · " + nodes[n][:60])
        depth = st.slider("Link depth", 1, 4, 2)
        links = wiki.neighborhood(db, project, focus, depth)
        dot = ["digraph G {", "rankdir=LR;", focus + ";"]
        for n in {focus} | {edge[k] for edge in links[:80] for k in ("src","dst")}:
            label = "".join(c if c.isalnum() or c in " .-" else " " for c in nodes[n][:36])
            dot.append(f'{n} [label="{n}  {label}"];')
        for edge in links[:80]:
            dot.append('{src} -> {dst} [label="{relation}"];'.format(**edge))
        st.graphviz_chart("\n".join(dot + ["}"]))
        if len(links) > 80:
            st.caption("Diagram limited to 80 links. Full neighborhood appears below.")
        for n in sorted({focus} | {e[k] for e in links for k in ("src", "dst")}):
            st.text(n + " · " + nodes[n])
        if links:
            st.dataframe(links)
        table, key = {"R": ("runs", "id"), "P": ("pages", "id"), "D": ("reviews", "seq"),
                      "V": ("rulings", "id")}[focus[0]]
        record = dict(db.execute(f"SELECT * FROM {table} WHERE {key}=?", (int(focus[1:]),)).fetchone())
        st.json(record)
