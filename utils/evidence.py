"""Explicit wiki scope, required properties and conservative ambiguity checks."""
from collections import defaultdict
import re


def clean(text):
    return " ".join(text.split())


def fields(page):
    """Metadata applies to one page version. Hints may prompt review but never retire a page."""
    labels = defaultdict(set)
    entries = []
    for raw in page["body"].splitlines():
        name, sep, content = raw.strip().partition(":")
        if not sep:
            continue
        name, content = name.casefold(), clean(content)
        if name in ("variant", "revision") and content:
            labels[name].add(content.casefold())
        elif name == "require" and content:
            entries.append((content.casefold(), None))
        elif name == "claim":
            key, eq, value = content.partition("=")
            if eq and key.strip():
                entries.append((key.strip().casefold(), value.strip()))

    ref = dict(ref=f"P{page['id']}", source=page["source"])
    for name, values in labels.items():
        ref[name] = ", ".join(sorted(values))
    if any(len(v) > 1 for v in labels.values()):
        ref["ambiguous"] = True
    metadata = page["title"] + " " + page["source"]
    for name, pattern in (("variant", r"\b(?:version|variant)\s+([\w.-]+)"),
                          ("revision", r"\brev(?:ision)?\.?\s+([\w.-]+)")):
        if name not in ref:
            hints = re.findall(pattern, metadata.casefold())
            if hints:
                ref[name + "_hint"] = sorted(set(hints))
    if re.search(r"(?im)^\s*supersedes\b", page["body"]) and not page["previous"]:
        ref["unlinked_revision"] = True
    return ref, entries


def collect(pages):
    claims = defaultdict(list)
    requirements = defaultdict(list)
    for page in pages:
        ref, entries = fields(page)
        for key, value in entries:
            identity = (ref.get("variant", ""), key)
            if value is None:
                requirements[identity].append(dict(ref, required=key))
            else:
                claims[identity].append(dict(ref, value=value))
    return claims, requirements


def ambiguous(refs):
    if any(r.get("ambiguous") for r in refs):
        return True
    if len({r["ref"] for r in refs}) < 2:
        return False
    for field in ("variant_hint", "revision_hint"):
        if len({tuple(r.get(field, [])) for r in refs}) > 1:
            return True
    revisions = {r["revision"] for r in refs if "revision" in r}
    return len(revisions) > 1 or any(r.get("unlinked_revision") for r in refs)


def compare(claims, requirements, comparable, add):
    for variant, key in claims.keys() | requirements.keys():
        refs = claims.get((variant, key), [])
        required = requirements.get((variant, key), [])
        subject = f"[{variant}] {key}" if variant else key
        known = {comparable(r["value"]) for r in refs if r["value"] not in ("", "?")}
        unknown = any(r["value"] in ("", "?") for r in refs)
        evidence = refs + required
        if ambiguous(refs) or any(r.get("ambiguous") for r in required):
            add("Scope", "Confirm scope for " + subject, evidence,
                "Set one Variant per page. Check revision lineage and archive superseded pages.")
        elif len(known) > 1:
            add("Conflict", "Reconcile " + subject, evidence,
                "Compare scope, units and dates. Cite the controlling source or obtain a new measurement.")
        elif known and unknown:
            add("Incomplete source", "Complete source for " + subject, evidence,
                "Verify the known value against each incomplete source before updating it.")
        elif not known:
            add("Gap", "Establish " + subject, evidence,
                "Record the missing value with its units, method and source.")
