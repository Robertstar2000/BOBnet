"""Rank approved lessons from current evidence and explicit review feedback."""
import re
from fractions import Fraction


SCHEMA = """
CREATE TABLE IF NOT EXISTS lesson_feedback(
 decision INTEGER NOT NULL REFERENCES reviews(seq),
 lesson INTEGER NOT NULL REFERENCES reviews(seq),
 value INTEGER NOT NULL CHECK(value IN (-1,1)),
 PRIMARY KEY(decision,lesson));
CREATE INDEX IF NOT EXISTS lesson_lookup ON lesson_feedback(lesson);
CREATE VIEW IF NOT EXISTS active_feedback AS
 SELECT r.project, f.decision, f.lesson, f.value FROM lesson_feedback f
 JOIN reviews d ON d.seq=f.decision JOIN runs r ON r.id=d.run
 WHERE d.verdict IN ('Revise','Adopt')
 AND NOT EXISTS(SELECT 1 FROM outdated WHERE node='D'||d.seq)
 AND NOT EXISTS(SELECT 1 FROM outdated WHERE node='D'||f.lesson);
"""


def words(text):
    return set(re.findall(r"\w{3,}", text.casefold())) - {
        "the", "and", "for", "with", "check", "this", "from", "that", "using", "verify"}


def linked_reviews(db, project, page):
    if not page:
        return {}
    # Follow explicit citations forward only. Never expand into unrelated users of a page.
    return dict(db.execute("""
        WITH RECURSIVE walk(id,depth) AS (
          SELECT id,0 FROM current_pages WHERE project=? AND id=?
          UNION SELECT dst,depth+1 FROM walk JOIN links ON src=walk.id
            JOIN current_pages p ON p.id=dst WHERE depth<2 AND p.project=?)
        SELECT origin,min(depth) FROM walk JOIN current_pages p ON p.id=walk.id
        WHERE origin IS NOT NULL GROUP BY origin""", (project, page["id"], project)))


def rank(db, project, rows, query, page=None):
    terms = words(query)
    linked = linked_reviews(db, project, page)
    votes = {r["lesson"]: (r["positive"], r["negative"]) for r in db.execute("""
        SELECT lesson,sum(value=1) AS positive,sum(value=-1) AS negative
        FROM active_feedback WHERE project=? GROUP BY lesson""", (project,))}
    matches = []
    for row in rows:
        if row["verdict"] != "Adopt" or row["outdated"]:
            continue
        seq = row["seq"]
        common = terms & words(row["data"]["goal"] + " " + row["note"])
        depth = linked.get(seq)
        if not common and depth is None:
            continue
        good, bad = votes.get(seq, (0, 0))
        score = len(common) + (3 - depth if depth is not None else 0)
        score += Fraction(2 * (good - bad), good + bad + 2)
        if score <= 0:
            continue
        matches.append(dict(run=row["id"], review=seq, lesson=row["note"],
                            matched=sorted(common), hops=depth, helpful=good,
                            unhelpful=bad, score=round(float(score), 4)))
    return sorted(matches, key=lambda m: (m["score"], m["run"]), reverse=True)[:3]


def record(db, row, decision, ratings):
    allowed = {m["review"] for m in row["data"]["memory"]}
    if not set(ratings) <= allowed or any(v not in (-1, 1) for v in ratings.values()):
        raise ValueError("Rate only lessons actually used by this revision.")
    db.executemany("INSERT INTO lesson_feedback VALUES(?,?,?)",
                   [(decision, key, value) for key, value in ratings.items()])


def guidance(context):
    """Provide verifiable options. Never silently change constraints or quantities."""
    result = []
    budget = context["budget"]
    if budget:
        margin = Fraction(budget["margin"])
        result.append(f"Total {budget['total']} · limit {context['limit']} · margin {margin}.")
        if margin < 0:
            items = [Fraction(i.strip()) for i in context["items"].split(",")]
            possible = [i+1 for i, value in enumerate(items) if value >= -margin]
            if possible:
                result.append(f"If adjustable, reduce one of items {possible} by {-margin}. "
                              "That leaves zero reserve. Verify feasibility and retest.")
            else:
                result.append(f"No single item covers the {-margin} shortfall. "
                              "Review multiple adjustable items with the owner.")
        elif margin == 0:
            result.append("No reserve remains. Check tolerances before accepting the result.")
        else:
            result.append(f"Compare combined uncertainty against the {margin} reserve.")
    else:
        result.append("No quantitative limit supplied. Verify the acceptance test manually.")
    lessons = context["memory"]
    if lessons:
        first = lessons[0]
        result.append(f"Compare the current evidence with lesson R{first['run']} first. "
                      "Check that its assumptions still apply.")
        if any(m["unhelpful"] for m in lessons):
            result.append("A reviewer found a retrieved lesson unhelpful. Inspect its applicability.")
    else:
        result.append("No eligible prior lesson found. Establish a baseline before generalizing.")
    return result
