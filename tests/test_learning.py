import tempfile
import unittest
from pathlib import Path

from utils import agent_manager as engine, memory_store as store, wiki


class Learning(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "journal.db"
        self.db = store.connect(self.path)
        self.addCleanup(self.db.close)

    def task(self, goal="Fixture mass", page=None, items="5,5"):
        ctx = engine.prepare(goal, "10 kg maximum", "Drawing", "Check with owner",
                             items, "10", store.recall(self.db, "A", goal, page))
        ctx["page"] = page
        return engine.run(ctx, "", True)

    def seed(self, goal="Fixture mass"):
        run = store.save(self.db, "A", None, self.task(goal))
        store.review(self.db, "A", run, "Adopt", "Include tolerances", "Reviewer")
        return run

    def test_feedback_reranks_after_restart_and_reverses(self):
        first, second = self.seed(), self.seed()
        before = self.task()
        self.assertEqual(before["memory"][0]["run"], second)
        run = store.save(self.db, "A", None, before)
        votes = {m["review"]: 1 if m["run"] == first else -1 for m in before["memory"]}
        store.review(self.db,"A",run,"Revise","Retry","Kim",votes)
        self.db.close()
        self.db = store.connect(self.path)
        self.addCleanup(self.db.close)
        after = self.task()
        self.assertEqual(after["memory"][0]["run"], first)
        self.assertIn("lesson R1 first",after["answer"])
        self.assertFalse(store.recall(self.db,"B","Fixture mass"))
        with self.assertRaises(ValueError):
            store.save(self.db,"A",None,before)
        relations = {e["relation"] for e in wiki.neighborhood(self.db,"A","D3")}
        self.assertTrue({"helpful","unhelpful"} <= relations)
        store.review(self.db,"A",run,"Withdraw","Undo","Kim")
        self.assertEqual(self.task()["memory"],before["memory"])

    def test_two_hops_and_invalidation(self):
        run = self.seed()
        lesson = wiki.search(self.db,"A")[0]
        a = wiki.write(self.db,"A","Assembly","Fixture","Rev A","Lee",[lesson["id"]])
        wiki.write(self.db,"A","Plan","Test","Rev B","Lee",[a])
        page = wiki.search(self.db,"A","plan")[0]
        self.assertEqual(self.task("Cooling")["memory"],[])
        ctx = self.task("Cooling",page)
        self.assertEqual(ctx["memory"][0]["hops"],2)
        store.review(self.db,"A",run,"Withdraw","Old","Lee")
        self.assertFalse(store.recall(self.db,"A","Cooling",page))
        with self.assertRaises(ValueError):
            store.save(self.db,"A",None,ctx)

    def test_unseen_vote_rolls_back_review(self):
        run = self.seed()
        with self.assertRaises(ValueError):
            store.review(self.db,"A",run,"Revise","Retry","Lee",{1:1})
        self.assertEqual(store.history(self.db,"A")[0]["verdict"],"Adopt")

    def test_independent_shortfall_check(self):
        self.assertIn("No reserve remains", self.task()["answer"])
        result = self.task(items="9,8,7")
        self.assertIn("No single item", result["answer"])
        self.assertFalse(result["checks"]["Budget within limit"])
        self.assertIn("17", self.task(items="17")["answer"])
