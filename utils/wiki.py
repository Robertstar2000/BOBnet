"""Versioned project pages and traversable SQLite provenance graph."""
SCHEMA = """
CREATE TABLE IF NOT EXISTS pages(
 id INTEGER PRIMARY KEY, project TEXT NOT NULL, title TEXT NOT NULL,
 body TEXT NOT NULL, source TEXT NOT NULL, author TEXT NOT NULL,
 previous INTEGER REFERENCES pages, origin INTEGER REFERENCES reviews,
 archived INTEGER NOT NULL DEFAULT 0, created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS page_lookup ON pages(project,title,id);
CREATE INDEX IF NOT EXISTS review_lookup ON reviews(run,seq);
CREATE TABLE IF NOT EXISTS links(
 src INTEGER REFERENCES pages, dst INTEGER REFERENCES pages, PRIMARY KEY(src,dst));
"""

# Upgrade existing 2.2 views together. No journal data is copied or discarded.
GRAPH = """
BEGIN IMMEDIATE;
DROP VIEW IF EXISTS current_pages;
DROP VIEW IF EXISTS outdated;
DROP VIEW IF EXISTS edges;
DROP VIEW IF EXISTS nodes;
CREATE VIEW current_pages AS
 SELECT p.* FROM pages p WHERE archived=0
 AND NOT EXISTS(SELECT 1 FROM pages n WHERE n.project=p.project AND n.title=p.title AND n.id>p.id)
 AND (origin IS NULL OR origin IN (SELECT max(seq) FROM reviews GROUP BY run))
 AND NOT EXISTS(SELECT 1 FROM outdated WHERE node='P'||p.id);
CREATE VIEW IF NOT EXISTS nodes AS
 SELECT project,'R'||id AS node,json_extract(data,'$.goal') AS label FROM runs
 UNION ALL SELECT project,'P'||id,title FROM pages
 UNION ALL SELECT r.project,'D'||v.seq,v.verdict FROM reviews v JOIN runs r ON v.run=r.id
 UNION ALL SELECT o.project,'V'||v.id,'Q'||o.id||' '||v.action
 FROM rulings v JOIN objectives o ON o.id=v.objective;
CREATE VIEW IF NOT EXISTS edges AS
 SELECT project,'R'||id AS src,'revises' AS relation,'R'||parent AS dst FROM runs WHERE parent IS NOT NULL
 UNION ALL SELECT project,'D'||seq,'reviews','R'||run FROM reviews JOIN runs ON runs.id=run
 UNION ALL SELECT project,'P'||id,'records','D'||origin FROM pages WHERE origin IS NOT NULL
 UNION ALL SELECT project,'P'||id,'revises','P'||previous FROM pages WHERE previous IS NOT NULL
 UNION ALL SELECT project,'P'||src,'links','P'||dst FROM links JOIN pages ON pages.id=src
 UNION ALL SELECT project,'R'||r.id,'learns','D'||json_extract(m.value,'$.review')
 FROM runs r,json_each(r.data,'$.memory') m
 UNION ALL SELECT project,'R'||id,'cites','P'||json_extract(data,'$.page.id')
 FROM runs WHERE json_extract(data,'$.page.id') IS NOT NULL
 UNION ALL SELECT r.project,'R'||r.id,'authorized by','V'||v.id
 FROM runs r JOIN rulings v ON v.id=json_extract(r.data,'$.objective.version')
 JOIN objectives o ON o.id=v.objective AND o.project=r.project
 WHERE o.id=json_extract(r.data,'$.objective.id') AND v.action='Approve'
 UNION ALL SELECT DISTINCT o.project,'V'||v.id,
 CASE WHEN json_extract(o.evidence,'$.kind')='Retest' THEN 'retests' ELSE 'based on' END,
 json_extract(e.value,'$.ref')
 FROM rulings v JOIN objectives o ON o.id=v.objective, json_each(o.evidence,'$.evidence') e
 UNION ALL SELECT o.project,'V'||v.id,'based on','D'||json_extract(e.value,'$.decision')
 FROM rulings v JOIN objectives o ON o.id=v.objective, json_each(o.evidence,'$.evidence') e
 WHERE json_extract(e.value,'$.decision') IS NOT NULL
 AND json_extract(o.evidence,'$.kind')<>'Retest';
CREATE VIEW IF NOT EXISTS outdated AS
 WITH RECURSIVE affected(node) AS (
    SELECT 'P'||p.id FROM pages p WHERE p.archived=1 OR EXISTS(
        SELECT 1 FROM pages n WHERE n.previous=p.id)
    UNION
    SELECT 'D'||seq FROM reviews WHERE seq NOT IN (SELECT max(seq) FROM reviews GROUP BY run)
    UNION
    SELECT 'V'||v.id FROM rulings v WHERE v.action='Approve'
      AND EXISTS(SELECT 1 FROM rulings newer WHERE newer.objective=v.objective AND newer.id>v.id)
    UNION
    SELECT e.src FROM edges e JOIN affected a ON e.dst=a.node
      WHERE e.relation IN ('records','reviews','learns','cites','links','authorized by','based on')
 ) SELECT node FROM affected;
CREATE INDEX IF NOT EXISTS ruling_lookup ON rulings(objective,id);
PRAGMA user_version=23;
COMMIT;
"""


def search(db, project, query=""):
    terms = query.casefold().split()
    rows = db.execute("SELECT * FROM current_pages WHERE project=? ORDER BY id DESC", (project,))
    return [dict(r) for r in rows if all(t in " ".join((r["title"], r["body"], r["source"])).casefold()
                                        for t in terms)]


def write(db, project, title, body, source, author, targets=(), previous=None, archive=False):
    title = title.strip()
    if not all(s.strip() for s in (title, body, source, author)) or title.startswith("Lesson #"):
        raise ValueError("Fill in all fields. Lesson # titles are reserved for reviews.")
    with db:
        db.execute("BEGIN IMMEDIATE")
        last = db.execute("SELECT max(id) FROM pages WHERE project=? AND title=?", (project, title)).fetchone()[0]
        if previous != last or (archive and last is None):
            raise ValueError("Page already exists or changed. Reopen the latest version.")
        if not set(targets) <= {r["id"] for r in search(db, project)}:
            raise ValueError("Choose current pages from this project.")
        ident = db.execute("""INSERT INTO pages(project,title,body,source,author,previous,archived)
                              VALUES(?,?,?,?,?,?,?)""",
                           (project,title,body,source,author,previous,int(archive))).lastrowid
        db.executemany("INSERT INTO links VALUES(?,?)", [(ident, t) for t in set(targets)])
        return ident


def neighborhood(db, project, node, depth=2):
    return [dict(r) for r in db.execute("""
      WITH RECURSIVE local AS (SELECT * FROM edges WHERE project=?
        UNION ALL SELECT project,'D'||decision,CASE value WHEN 1 THEN 'helpful' ELSE 'unhelpful' END,
        'D'||lesson FROM active_feedback WHERE project=?),
      walk(n,d) AS (SELECT ?,0 UNION
        SELECT CASE WHEN src=n THEN dst ELSE src END,d+1 FROM local
        JOIN walk ON src=n OR dst=n WHERE d<?)
      SELECT DISTINCT src,relation,dst FROM local WHERE src IN (SELECT n FROM walk)
        AND dst IN (SELECT n FROM walk) ORDER BY src,dst""", (project,project,node,min(4,depth)))]
