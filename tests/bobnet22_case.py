"""Synthetic fixtures for BOBnet. Run unittest discovery from the project root."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from utils import agent_manager as manager, cognition as loop, memory_store as store, wiki

PROJECT = "Synthetic vehicle"
OTHER = "Synthetic vehicle B"
ACTOR = "Test reviewer"


class Journal(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.path = self.home / "journal.db"
        self.db = store.connect(self.path)
        self.addCleanup(self.db.close)

    def sql(self, statement, *args):
        return [tuple(r) for r in self.db.execute(statement, args)]

    def page(self, title, body, *, project=PROJECT, source=None, **kwargs):
        return wiki.write(self.db, project, title, body, source or "Spec " + title,
                          ACTOR, **kwargs)

    def scan(self, project=PROJECT):
        count = loop.scan(self.db, project, ACTOR)
        items = list(loop.queue(self.db, project, fresh=True).values())
        self.assertEqual(count, len(items))
        return items

    def one(self, kind):
        items = self.scan()
        self.assertEqual(len(items), 1, items)
        self.assertEqual(items[0]["kind"], kind)
        return items[0]

    def decide(self, item, action, note="Review the specification"):
        loop.decide(self.db, PROJECT, item["id"], item["version"], action, ACTOR, note)
        return loop.queue(self.db, PROJECT, fresh=True)[item["id"]]

    def approve(self):
        page = self.page("Carrier", "Claim: carrier mass = ?")
        item = self.decide(self.one("Gap"), "Approve")
        return page, item

    def draft(self, item=None, *, limit="", items="", goal="Carrier allocation", page=None):
        if item:
            goal = item["goal"]
        data = manager.prepare(goal, item["test"] if item else "Check allocation",
                               "Synthetic source", "Local test only", items, limit,
                               store.recall(self.db, PROJECT, goal, page))
        data["page"] = page
        if item:
            data["objective"] = {"id": item["id"], "version": item["version"]}
        return manager.run(data, "", authorized=True, online=False)

    def adopt(self, run):
        store.review(self.db, PROJECT, run, "Adopt", "Carrier allocation verified", ACTOR)
