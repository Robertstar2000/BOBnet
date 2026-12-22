import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from utils import agent_manager as manager, memory_store as store, wiki, api_dispatcher


class Workflow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "test.db"
        self.db = store.connect(self.path)
        self.addCleanup(self.db.close)

    def task(self, items="6,4", page=None):
        ctx = manager.prepare("Fixture mass", "Verify 10 kg limit", "Rev A", "Owner approval",
                              items, "10", store.recall(self.db, "A", "Fixture mass"))
        ctx["page"] = page
        return ctx

    def save(self, ctx, parent=None):
        return store.save(self.db, "A", parent, manager.run(ctx, "kg", True))

    def test_fail_revise_adopt_recall_withdraw(self):
        first = self.save(self.task("6,5"))
        with self.assertRaises(ValueError):
            store.review(self.db, "A", first, "Adopt", "No", "R")
        store.review(self.db, "A", first, "Revise", "Reduce", "R")
        second = self.save(self.task(), first)
        store.review(self.db, "A", second, "Adopt", "Use measured mass", "R")
        self.assertEqual(len(wiki.search(self.db, "A", "MEASURED")), 1)
        self.assertEqual(store.recall(self.db, "B", "mass"), [])
        third = self.save(self.task(), second)
        self.assertEqual({x["relation"] for x in wiki.neighborhood(self.db,"A",f"R{third}",4)},
                         {"revises", "records", "learns", "reviews"})
        old = self.task()
        store.review(self.db, "A", second, "Withdraw", "Outdated", "R")
        self.assertFalse(wiki.search(self.db, "A"))
        self.assertEqual(self.task()["memory"], [])
        with self.assertRaises(ValueError):
            self.save(old)

    def test_pages_versions_and_restart(self):
        p = wiki.write(self.db,"A","Plate","2 holes","A1","R")
        q = wiki.write(self.db,"A","Fixture","Holes","A2","R",[p])
        ctx = self.task(page=wiki.search(self.db,"A","fixture")[0])
        run = self.save(ctx)
        self.db.close()
        db = store.connect(self.path)
        self.addCleanup(db.close)
        self.assertEqual(len(wiki.neighborhood(db, "A", f"R{run}")), 2)
        self.assertFalse(wiki.neighborhood(db, "B", f"P{q}"))
        with self.assertRaises(ValueError):
            wiki.write(db,"B","Borrow","x","b","R",[p])
        new = wiki.write(db,"A","Fixture","4 holes","A3","R",previous=q)
        with self.assertRaises(ValueError):
            store.review(db,"A",run,"Adopt","Old","R")
        with self.assertRaises(ValueError):
            wiki.write(db,"A","Fixture","Overwrite","A4","R",previous=q)
        wiki.write(db,"A","Fixture","4 holes","A3","R",previous=new,archive=True)
        self.assertFalse(wiki.search(db,"A","fixture"))
        self.assertTrue(wiki.neighborhood(db,"A",f"P{q}"))

    def test_exact_arithmetic_and_invalid_inputs(self):
        self.assertTrue(manager.budget("0.1,0.2","0.3")["within_limit"])
        for items in ("-4", "nan", "2,", "1e300", "1/0"):
            with self.assertRaises(ValueError):
                manager.budget(items,"1")

    def test_permission_and_model_checks(self):
        with patch.object(api_dispatcher,"draft",return_value=("test","Approved")) as model:
            for allowed, consent in ((False,True),(True,False)):
                with self.assertRaises(ValueError):
                    manager.run(self.task(),"",allowed,True,consent)
            model.assert_not_called()
            result = manager.run(self.task("9,9"),"kg",True,True,True)
            self.assertFalse(result["checks"]["Budget within limit"])
            self.assertFalse(result["checks"]["Includes kg"])

    @patch.dict(os.environ, OPENAI_API_KEY="test-only", BOBNET_MODEL="test")
    def test_provider_contract(self):
        def send(req, timeout):
            self.assertFalse(json.loads(req.data)["store"])
            self.assertNotIn(b"test-only",req.data)
            return io.BytesIO(b'{"status":"completed","output":[{"type":"message","content":[{"type":"output_text","text":"Draft"}]}]}')
        self.assertEqual(api_dispatcher.draft(self.task(),send),("test","Draft"))
        with self.assertRaises(ValueError):
            api_dispatcher.draft(self.task(),lambda *a, **kw: io.BytesIO(b'{}'))

    def test_changed_wiki_invalidates_dependent_learning(self):
        p = wiki.write(self.db,"A","Mass","Estimate","Rev A","Engineer")
        run = self.save(self.task(page=wiki.search(self.db,"A")[0]))
        store.review(self.db,"A",run,"Adopt","Fixture mass estimate","R")
        child = self.save(self.task())
        store.review(self.db,"A",child,"Adopt","Fixture check","R")
        wiki.write(self.db,"A","Mass","Updated","Rev B","Engineer", previous=p)
        self.assertEqual(store.recall(self.db,"A","fixture"), [])
        self.assertTrue(all(r["outdated"] for r in store.history(self.db,"A")))
        self.assertEqual(len(wiki.search(self.db,"A")),1)
        fresh = self.save(self.task(), child)
        store.review(self.db,"A",fresh,"Adopt","Fixture rechecked","R")
        self.assertEqual(len(store.recall(self.db,"A","fixture")),1)
