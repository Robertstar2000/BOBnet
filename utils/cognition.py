"""Local review ledger. No model calls, outbound traffic or unreviewed actions."""
from fractions import Fraction
import json
import logging
import re
import sqlite3
import time

from utils import evidence

SCHEMA = """
CREATE TABLE IF NOT EXISTS review_clock(
 project TEXT PRIMARY KEY, hours INTEGER NOT NULL, due INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS review_retry(
 project TEXT PRIMARY KEY, attempts INTEGER NOT NULL, retry_at INTEGER NOT NULL, error TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cycle_log(
 id INTEGER PRIMARY KEY, project TEXT, at INTEGER, actor TEXT, event TEXT, count INTEGER);
CREATE TABLE IF NOT EXISTS objectives(
 id INTEGER PRIMARY KEY, project TEXT NOT NULL, evidence TEXT NOT NULL,
 first_cycle INTEGER REFERENCES cycle_log, last_cycle INTEGER REFERENCES cycle_log,
 active INTEGER NOT NULL DEFAULT 1);
CREATE UNIQUE INDEX IF NOT EXISTS active_question ON objectives(project,evidence) WHERE active=1;
CREATE TABLE IF NOT EXISTS rulings(
 id INTEGER PRIMARY KEY, objective INTEGER REFERENCES objectives, action TEXT,
 actor TEXT, rationale TEXT, page INTEGER REFERENCES pages, at INTEGER);
"""


clean = evidence.clean


UNITS = {"kg": ("mass",1000), "g": ("mass",1), "mg": ("mass",Fraction(1,1000)),
         "m": ("length",1000), "cm": ("length",10), "mm": ("length",1),
         "Pa": ("pressure",1), "kPa": ("pressure",1000), "MPa": ("pressure",1000000)}


def comparable(value):
    """Compare only simple decimals in explicit, compatible units. Keep originals."""
    match = re.fullmatch(r"([+-]?(?:[0-9]{1,24}|[0-9]{1,3}(?:,[0-9]{3}){1,7})(?:[.][0-9]{1,12})?) *([a-zA-Z]*)", value)
    if not match or (match[2] and match[2] not in UNITS):
        return ("text", value)
    dimension, scale = UNITS.get(match[2], ("number",1))
    return dimension, Fraction(match[1].replace(",", "")) * scale


def findings(db, project):
    from utils import memory_store as store, wiki
    claims, requirements = evidence.collect(wiki.search(db, project))
    results = []

    def add(kind, goal, evidence, test):
        results.append(dict(kind=kind, goal=goal, evidence=evidence, test=test))

    rows = store.history(db, project)
    # Revoked work remains historical. Only current evidence can propose its successor.
    suspended = {r[0] for r in db.execute("""
        SELECT v.id FROM rulings v JOIN objectives o ON o.id=v.objective
        JOIN outdated x ON x.node='V'||v.id WHERE o.project=?""", (project,))}
    # A pending edit may address a failed check but cannot replace an adopted baseline.
    revised = {r["parent"] for r in rows if r["verdict"] != "Withdraw"}
    parents = {r["id"]: r["parent"] for r in rows}
    replaced = set()
    for row in rows:
        if row["verdict"] == "Adopt" and not row["outdated"]:
            ancestor = row["parent"]
            while ancestor and ancestor not in replaced:
                replaced.add(ancestor)
                ancestor = parents.get(ancestor)
    for r in rows:
        if r["verdict"] == "Withdraw" or r["id"] in replaced:
            continue
        if r["id"] in revised and r["verdict"] != "Adopt":
            continue
        d = r["data"]
        if d.get("objective", {}).get("version") in suspended:
            continue
        ref = dict(ref=f"R{r['id']}", source=d["source"], decision=r["seq"])
        failed = [k for k, v in d["checks"].items() if not v]
        if r["outdated"] or failed or r["verdict"] == "Revise":
            reason = "Refresh outdated evidence" if r["outdated"] else "Correct and retest"
            add("Retest", reason + " for " + d["goal"], [dict(ref, failed=failed, note=r["note"])], d["test"])
        elif r["verdict"] == "Adopt" and d["limit"]:
            key = "Budget limit for " + clean(d["goal"]).casefold()
            claims[("", key)].append(dict(ref, value=str(Fraction(d["limit"]))))
    evidence.compare(claims, requirements, comparable, add)
    for row in db.execute("""SELECT lesson,group_concat(decision) AS votes FROM active_feedback
           WHERE project=? GROUP BY lesson HAVING min(value)<0 AND max(value)>0""", (project,)):
        add("Mixed feedback", f"Test when lesson D{row['lesson']} applies",
            [{"ref": "D"+v} for v in sorted(row["votes"].split(","))],
            "Compare the successful and unsuccessful cases and identify a reproducible boundary.")
    return {json.dumps(r, sort_keys=True, ensure_ascii=False) for r in results}


def schedule(db, project, hours, actor, now=None):
    if not actor.strip() or hours not in (0, 1, 6, 24, 168):
        raise ValueError("Choose an interval and identify the scheduler owner.")
    now = int(time.time() if now is None else now)
    with db:
        db.execute("DELETE FROM review_retry WHERE project=?", (project,))
        db.execute("INSERT OR REPLACE INTO review_clock VALUES(?,?,?)", (project,hours,now))
        db.execute("INSERT INTO cycle_log(project,at,actor,event) VALUES(?,?,?,?)",
                   (project,now,actor,f"Schedule hours {hours}"))


def scan(db, project, actor=None, now=None):
    now = int(time.time() if now is None else now)
    with db:
        db.execute("BEGIN IMMEDIATE")
        clock = db.execute("SELECT * FROM review_clock WHERE project=?", (project,)).fetchone()
        if actor is None:
            if not clock or not clock["hours"] or clock["due"] > now:
                return None
            if db.execute("SELECT 1 FROM review_retry WHERE project=? AND retry_at>?",
                          (project, now)).fetchone():
                return None
            actor = "Scheduled"
        elif not actor.strip():
            raise ValueError("Identify the reviewer.")
        found = findings(db, project)
        cycle = db.execute("INSERT INTO cycle_log(project,at,actor,event,count) VALUES(?,?,?,?,?)",
                           (project,now,actor,"Scan",len(found))).lastrowid
        for evidence in sorted(found):
            db.execute("""INSERT INTO objectives(project,evidence,first_cycle,last_cycle)
               VALUES(?,?,?,?) ON CONFLICT(project,evidence) WHERE active=1
               DO UPDATE SET last_cycle=excluded.last_cycle""",(project,evidence,cycle,cycle))
        for item in queue(db,project).values():
            if item["last_cycle"] != cycle and item["page"]:
                retire(db,project,item["page"],actor)
        db.execute("UPDATE objectives SET active=0 WHERE project=? AND active=1 AND last_cycle<>?",
                   (project,cycle))
        if clock and clock["hours"]:
            db.execute("UPDATE review_clock SET due=? WHERE project=?", (now+3600*clock["hours"],project))
        db.execute("DELETE FROM review_retry WHERE project=?", (project,))
        return len(found)


def record_failure(db, project, due, exc, now):
    """Retain the overdue clock. Never delay a schedule another writer has advanced."""
    error = type(exc).__name__
    with db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM review_clock WHERE project=? AND due=? AND hours>0",
                          (project, due)).fetchone():
            return
        old = db.execute("SELECT attempts FROM review_retry WHERE project=?", (project,)).fetchone()
        count = old[0] + 1 if old else 1
        delay = min(3600, 60 * 2 ** min(count - 1, 6))
        db.execute("INSERT OR REPLACE INTO review_retry VALUES(?,?,?,?)",
                   (project, count, now + delay, error))
        db.execute("INSERT INTO cycle_log(project,at,actor,event,count) VALUES(?,?,?,?,?)",
                   (project, now, "Scheduled", f"Scan failed ({error}), retry in {delay}s", count))


def tick(db, project=None):
    """Try each due project once. Return failures for command-line monitoring."""
    now = int(time.time())
    due = db.execute("""SELECT c.project,c.due FROM review_clock c
                        LEFT JOIN review_retry r ON r.project=c.project
                        WHERE c.hours>0 AND c.due<=? AND coalesce(r.retry_at,0)<=?
                        AND (? IS NULL OR c.project=?) ORDER BY c.due,c.project""",
                     (now, now, project, project)).fetchall()
    failures = []
    for row in due:
        name = row["project"]
        try:
            scan(db, name, now=now)
        except Exception as exc:
            # Isolate each project, including unexpected parser failures.
            db.rollback()
            failures.append(name)
            logging.error("Review failed for %r (%s)", name, type(exc).__name__)
            try:
                record_failure(db, name, row["due"], exc, now)
            except sqlite3.Error:
                logging.error("Could not persist retry for %r", name)
    return failures


def queue(db, project, fresh=False):
    live = findings(db,project) if fresh else None
    rows = db.execute("""SELECT o.*,r.id AS version,r.action,r.rationale,r.page
      FROM objectives o LEFT JOIN rulings r ON r.id=(
        SELECT max(id) FROM rulings WHERE objective=o.id)
      WHERE o.project=? AND active=1 ORDER BY o.id DESC""",(project,))
    return {r["id"]:dict(r, **json.loads(r["evidence"]), snapshot=r["evidence"])
            for r in rows if live is None or r["evidence"] in live}


def decide(db, project, ident, version, action, actor, note):
    if not actor.strip() or not note.strip() or action not in ("Approve","Dismiss","Resolve","Reopen"):
        raise ValueError("Enter reviewer and supporting rationale.")
    with db:
        db.execute("BEGIN IMMEDIATE")
        item = queue(db, project, True).get(ident)
        if not item or item["version"] != version:
            raise ValueError("Evidence or decision changed. Scan again.")
        if bool(item["action"] in ("Approve","Resolve","Dismiss")) != (action=="Reopen"):
            raise ValueError("Reopen the item before changing its disposition.")
        page = None
        if action == "Resolve":
            if item["kind"] != "Conflict":
                raise ValueError("Only conflicts accept reconciliation.")
            refs = list(dict.fromkeys(e["ref"] for e in item["evidence"]))
            title = f"Resolution Q{ident} · {version or 0}"
            if db.execute("SELECT 1 FROM pages WHERE project=? AND title=?", (project,title)).fetchone():
                raise ValueError("Resolution page name already exists. Reopen after dismissing to start a new version.")
            page = db.execute("""INSERT INTO pages(project,title,body,source,author)
                VALUES(?,?,?,?,?)""",(project,title,
                "Reviewer conclusion · " + clean(note),", ".join(refs),actor)).lastrowid
            db.executemany("INSERT INTO links VALUES(?,?)",[(page,int(r[1:])) for r in refs if r.startswith("P")])
        if action == "Reopen" and item["page"]:
            retire(db, project, item["page"], actor)
        db.execute("""INSERT INTO rulings(objective,action,actor,rationale,page,at)
                      VALUES(?,?,?,?,?,?)""",(ident,action,actor,note,page,int(time.time())))


def retire(db, project, page, actor):
    db.execute("""INSERT INTO pages(project,title,body,source,author,previous,archived)
        SELECT project,title,body,source,?,id,1 FROM pages p WHERE id=? AND project=?
        AND NOT EXISTS(SELECT 1 FROM pages WHERE previous=p.id)""",(actor,page,project))


def validate(db, project, context):
    if "objective" in context:
        ref = context["objective"]
        current = queue(db, project, True).get(ref["id"])
        if not current or current["action"] != "Approve" or current["version"] != ref["version"]:
            raise ValueError("Objective changed. Prepare a new task.")
