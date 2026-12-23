"""Local review ledger. No model calls, outbound traffic or unreviewed actions."""
from collections import defaultdict
from fractions import Fraction
import json
import time
import re

SCHEMA = """
CREATE TABLE IF NOT EXISTS review_clock(
 project TEXT PRIMARY KEY, hours INTEGER NOT NULL, due INTEGER NOT NULL);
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


def clean(text):
    return " ".join(text.split())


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
    claims = defaultdict(list)
    results = []

    def add(kind, goal, evidence, test):
        results.append(dict(kind=kind, goal=goal, evidence=evidence, test=test))

    for p in wiki.search(db, project):
        for line in p["body"].splitlines():
            line = line.strip()
            if not line.lower().startswith("claim:") or "=" not in line:
                continue
            key, value = map(clean, line[6:].split("=", 1))
            if key:
                claims[key.casefold()].append(dict(ref=f"P{p['id']}", value=value,
                                                  source=p["source"]))
    rows = store.history(db, project)
    revised = {r["parent"] for r in rows if r["verdict"] != "Withdraw"}
    for r in rows:
        if r["verdict"] == "Withdraw" or r["id"] in revised:
            continue
        d = r["data"]
        ref = dict(ref=f"R{r['id']}", source=d["source"], decision=r["seq"])
        failed = [k for k, v in d["checks"].items() if not v]
        if r["outdated"] or failed or r["verdict"] == "Revise":
            reason = "Refresh outdated evidence" if r["outdated"] else "Correct and retest"
            add("Retest", reason + " for " + d["goal"], [dict(ref, failed=failed, note=r["note"])], d["test"])
        elif r["verdict"] == "Adopt" and d["limit"]:
            key = "Budget limit for " + clean(d["goal"]).casefold()
            claims[key].append(dict(ref, value=str(Fraction(d["limit"]))))
    for key, refs in claims.items():
        known = {comparable(v["value"]) for v in refs if v["value"] not in ("", "?")}
        if len(known) > 1:
            add("Conflict", "Reconcile " + key, refs,
                "Compare scope, units and dates. Cite the controlling source or obtain a new measurement.")
        elif any(v["value"] in ("", "?") for v in refs):
            add("Gap", "Establish " + key, refs,
                "Record the missing value with its units, method and source.")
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
        return len(found)


def tick(db):
    for row in db.execute("SELECT project FROM review_clock WHERE hours>0 AND due<=?",
                          (int(time.time()),)).fetchall():
        scan(db,row["project"])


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
            refs = [e["ref"] for e in item["evidence"]]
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
