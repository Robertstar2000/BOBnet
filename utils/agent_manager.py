"""Bounded handoffs. No arbitrary commands, code generation or self-editing."""
from fractions import Fraction
import re

from utils import api_dispatcher


def budget(items, limit):
    if not items and not limit:
        return None
    values = [x.strip() for x in items.split(",")] + [limit]
    if len(values) > 101 or not all(re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,6})?", x) for x in values):
        raise ValueError("Use up to 100 nonnegative decimal quantities and a limit.")
    nums = list(map(Fraction, values))
    total = sum(nums[:-1])
    return {"total": str(total), "margin": str(nums[-1] - total), "within_limit": total <= nums[-1]}


def prepare(goal, test, source, impact, items, limit, memory, feedback=""):
    if not all(x.strip() for x in (goal, test, source, impact)):
        raise ValueError("Complete the goal, test, evidence and impact review.")
    return dict(goal=goal, test=test, source=source, impact=impact, items=items,
                limit=limit, budget=budget(items, limit), memory=memory, feedback=feedback)


def evaluate(context, answer, required):
    checks = {"Draft present": bool(answer.strip())}
    if context["budget"] is not None:
        checks["Budget within limit"] = context["budget"]["within_limit"]
    for term in required.split(","):
        if term.strip():
            checks["Includes " + term.strip()] = term.strip().casefold() in answer.casefold()
    return checks


def run(context, required, authorized, online=False, consent=False):
    if not authorized or (online and not consent):
        raise ValueError("Human review or model consent missing.")
    if online:
        model, answer = api_dispatcher.draft(context)
    else:
        model = "Local checklist"
        b = context["budget"]
        action = "Collect measurements and compare with the acceptance test."
        if b:
            action = ("Check the remaining margin against uncertainty." if b["within_limit"]
                      else "Reduce allocations by at least " + str(-Fraction(b["margin"])) + " and retest.")
        if context.get("page"):
            action += "\nWiki source · " + context["page"]["body"]
        answer = "\n".join([action, "Evidence: " + context["source"],
                            "Test: " + context["test"], "Impact: " + context["impact"],
                            "Revision guidance: " + (context["feedback"] or "Initial draft"),
                            *[f"Prior lesson #{m['run']}: {m['lesson']}" for m in context["memory"]]])
    return dict(**context, model=model, answer=answer, required=required,
                checks=evaluate(context, answer, required), authorized=True, sent=online)
