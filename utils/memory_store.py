"""Single-user SQLite journal. Public code, private runtime data."""
import json
import os
from pathlib import Path
import sqlite3
from utils import wiki, learning, cognition


def connect(path=None):
    if path is None:
        root = Path(os.environ.get("BOBNET_HOME", Path.home() / ".bobnet"))
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = root / "journal.db"
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.executescript("""
    PRAGMA foreign_keys=ON;
    CREATE TABLE IF NOT EXISTS runs(
      id INTEGER PRIMARY KEY, project TEXT NOT NULL, parent INTEGER REFERENCES runs,
      data TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS reviews(
      seq INTEGER PRIMARY KEY, run INTEGER REFERENCES runs, verdict TEXT NOT NULL,
      note TEXT NOT NULL, reviewer TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP);
    """)
    db.executescript(wiki.SCHEMA)
    db.executescript(learning.SCHEMA)
    db.executescript(cognition.SCHEMA)
    if db.execute("PRAGMA user_version").fetchone()[0] < 23:
        db.executescript(wiki.GRAPH)
    return db


def history(db, project):
    return [dict(row, data=json.loads(row["data"])) for row in db.execute("""
      SELECT r.*, v.verdict, v.note, v.reviewer, v.seq, v.created AS reviewed,
      EXISTS(SELECT 1 FROM outdated WHERE node='R'||r.id) AS outdated
      FROM runs r LEFT JOIN reviews v ON v.seq=(
        SELECT max(seq) FROM reviews WHERE run=r.id)
      WHERE r.project=? ORDER BY r.id DESC""", (project,))]


def recall(db, project, query, page=None):
    return learning.rank(db, project, history(db, project), query, page)


def save(db, project, parent, data):
    with db:
        db.execute("BEGIN IMMEDIATE")
        rows = history(db, project)
        if parent is not None:
            previous = next((r for r in rows if r["id"] == parent), None)
            if previous is None:
                raise ValueError("Parent must belong to this project.")
            original = previous["data"].get("objective")
            if original and data.get("objective", {}).get("id") != original["id"]:
                raise ValueError("Keep the original objective or start an independent task.")
        cognition.validate(db, project, data)
        validate_page(db, project, data.get("page"))
        if data["memory"] != recall(db, project, data["goal"], data.get("page")):
            raise ValueError("Memory changed. Refresh before saving.")
        return db.execute("INSERT INTO runs(project,parent,data) VALUES(?,?,?)",
                          (project, parent, json.dumps(data))).lastrowid


def review(db, project, run, verdict, note, reviewer, ratings=None):
    if verdict not in ("Adopt", "Revise", "Withdraw") or not note.strip() or not reviewer.strip():
        raise ValueError("Supply a decision, feedback and reviewer.")
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = next((r for r in history(db, project) if r["id"] == run), None)
        if row and verdict == "Adopt":
            cognition.validate(db, project, row["data"])
        if not row or (verdict == "Adopt" and (row["outdated"] or not all(row["data"]["checks"].values()))):
            raise ValueError("Resolve failed checks or outdated sources in a new revision before adoption.")
        event = db.execute("INSERT INTO reviews(run,verdict,note,reviewer) VALUES(?,?,?,?)",
                   (run, verdict, note.strip(), reviewer.strip()))
        if ratings and (verdict == "Withdraw" or row["outdated"]):
            raise ValueError("Only active revisions can supply ratings.")
        learning.record(db, row, event.lastrowid, ratings or {})
        if verdict == "Adopt":
            validate_page(db, project, row["data"].get("page"))
            title = f"Lesson #{run}"
            db.execute("""INSERT INTO pages(project,title,body,source,author,origin,previous)
                VALUES(?,?,?,?,?,?,(SELECT max(id) FROM pages WHERE project=? AND title=?))""",
                (project,title,note.strip(),row["data"]["source"],reviewer,event.lastrowid,project,title))


def validate_page(db, project, page):
    if page and page not in wiki.search(db, project):
        raise ValueError("Wiki source changed. Prepare a fresh revision.")
