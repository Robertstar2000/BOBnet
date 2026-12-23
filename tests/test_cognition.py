import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from utils import cognition as loop, memory_store as store, wiki, agent_manager as agent


class CognitiveLoop(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.home = root.name
        self.db = store.connect(Path(root.name)/"journal.db")
        self.addCleanup(self.db.close)

    def page(self, title, value, previous=None):
        return wiki.write(self.db,"A",title,"Claim: mass (kg) = " + value,"Drawing "+title,"Kim",previous=previous)

    def first(self):
        return next(iter(loop.queue(self.db,"A",True).values()))

    def test_restart_and_idempotence(self):
        self.page("A","?")
        self.assertIsNone(loop.scan(self.db,"A"))
        loop.schedule(self.db,"A",24,"Kim",now=100)
        self.assertEqual(loop.scan(self.db,"A",now=100),1)
        self.assertIsNone(loop.scan(self.db,"A",now=101))
        subprocess.run([sys.executable,"review_worker.py"],env=dict(os.environ,BOBNET_HOME=self.home),check=True)
        self.assertEqual(self.db.execute("SELECT count(*) FROM objectives").fetchone()[0],1)
        self.assertEqual(self.db.execute("SELECT count(*) FROM cycle_log WHERE event='Scan'").fetchone()[0],2)
        loop.schedule(self.db,"A",0,"Kim")
        self.assertIsNone(loop.scan(self.db,"A",now=9999999999))
        self.assertFalse(loop.queue(self.db,"B"))

    def test_conflict_resolution_and_rollback(self):
        self.page("A","5")
        self.page("B","6")
        loop.scan(self.db,"A","Kim")
        q = self.first()
        self.assertEqual(q["kind"],"Conflict")
        loop.decide(self.db,"A",q["id"],None,"Resolve","Kim","6 kg per B")
        self.assertEqual(len(wiki.search(self.db,"A")),3)
        with self.assertRaises(ValueError):
            loop.decide(self.db,"A",q["id"],None,"Dismiss","Kim","stale")
        loop.decide(self.db,"A",q["id"],self.first()["version"],"Reopen","Kim","Review units")
        self.assertEqual(len(wiki.search(self.db,"A")),2)
        self.assertEqual(self.db.execute("SELECT count(*) FROM rulings").fetchone()[0],2)

    def test_changed_source_cancels_approval(self):
        p = self.page("A","?")
        loop.scan(self.db,"A","Kim")
        q = self.first()
        with self.assertRaises(ValueError):
            loop.decide(self.db,"B",q["id"],None,"Approve","Kim","Invalid")
        loop.decide(self.db,"A",q["id"],None,"Approve","Kim","Measure")
        ctx = {"objective":{"id":q["id"], "version":self.first()["version"]}}
        loop.validate(self.db,"A",ctx)
        self.page("A","7",p)
        with self.assertRaises(ValueError):
            loop.validate(self.db,"A",ctx)
        self.assertEqual(loop.scan(self.db,"A","Kim"),0)
        self.assertFalse(loop.queue(self.db,"A"))

    def test_failed_check_and_revised_budget(self):
        for limit in ("4","6","7"):
            ctx = agent.prepare("Fixture","Test","Spec","Review","5",limit,store.recall(self.db,"A","Fixture"))
            run = store.save(self.db,"A",None,agent.run(ctx,"",True))
            if limit != "4":
                store.review(self.db,"A",run,"Adopt","Approved example","Kim")
        loop.scan(self.db,"A","Kim")
        self.assertEqual({q["kind"] for q in loop.queue(self.db,"A").values()},{"Conflict","Retest"})

    def test_equivalent_units_preserve_originals(self):
        self.page("A","1 kg")
        p = self.page("B","1,000 g")
        self.assertEqual(loop.scan(self.db,"A","Kim"),0)
        self.page("B","999 g",p)
        self.assertEqual(loop.scan(self.db,"A","Kim"),1)
        self.assertEqual({e["value"] for e in self.first()["evidence"]},{"1 kg","999 g"})
        self.assertNotEqual(loop.comparable("1 kg"),loop.comparable("1 mm"))
        self.assertEqual(loop.comparable("0.1 MPa"),loop.comparable("100 kPa"))
        self.assertEqual(loop.comparable("1000 mm"),loop.comparable("1 m"))
