"""Integration checks for journal upgrades, active authority, scope and worker recovery."""
from contextlib import closing
from pathlib import Path
import os
import subprocess
import sys
from unittest.mock import patch

from utils import cognition as loop, memory_store as store, wiki
if __package__:
    from .bobnet22_case import ACTOR, Journal, OTHER, PROJECT
else:
    from bobnet22_case import ACTOR, Journal, OTHER, PROJECT


class Review23(Journal):
    def test_scoped_requirements_only_match_their_own_variant(self):
        p = self.page("Checklist", "Variant: A\nRequire: Battery   mass\nRequire: count")
        self.page("A", "Variant: a\nClaim: count = 3")
        self.page("B", "Variant: B\nClaim: battery mass = 2 kg\nClaim: count = 7")
        self.page("Independent", "Variant: A\nClaim: battery mass = 1 kg", project=OTHER)
        gap = self.one("Gap")
        self.assertEqual(gap["goal"], "Establish [a] battery mass")
        self.assertEqual(gap["evidence"][0]["ref"], f"P{p}")
        self.page("A weight", "Variant: A\nClaim: battery mass = 1 kg")
        self.assertEqual(self.scan(), [])
        self.page("A disputed", "Variant: A\nClaim: battery mass = 900 g")
        self.assertEqual(self.one("Conflict")["goal"], "Reconcile [a] battery mass")

    def test_revision_is_not_a_vote_and_historical_source_remains(self):
        p = self.page("Original", "Variant: A\nRevision: 1\nClaim: length = 2 m")
        self.page("Copy", "Variant: A\nRevision: 2\nClaim: length = 1 m")
        self.one("Scope")
        self.assertEqual(len(wiki.search(self.db, PROJECT)), 2)
        self.page("Original", "Archived", previous=p, archive=True)
        self.assertEqual(self.scan(), [])
        self.assertEqual(self.sql("SELECT COUNT(*) FROM pages"), [(3,)])

    def test_inconsistent_page_scope_needs_human_review(self):
        self.page("Ambiguous", "Variant: A\nVariant: B\nClaim: length = 1 m")
        self.one("Scope")

    def test_reopen_invalidates_lesson_descendants_and_revision_binding(self):
        page, q = self.approve()
        parent = store.save(self.db, PROJECT, None, self.draft(q))
        self.adopt(parent)
        child = store.save(self.db, PROJECT, None, self.draft(goal="Carrier mass reuse"))
        self.adopt(child)
        relations = wiki.neighborhood(self.db, PROJECT, f"R{parent}")
        self.assertIn((f"V{q['version']}", "based on", f"P{page}"),
                      [(r["src"], r["relation"], r["dst"]) for r in relations])
        with self.assertRaisesRegex(ValueError, "original objective"):
            store.save(self.db, PROJECT, parent, self.draft())
        reopened = self.decide(q, "Reopen")
        self.assertFalse(store.recall(self.db, PROJECT, "carrier mass"))
        self.assertTrue(all(r["outdated"] for r in store.history(self.db, PROJECT)))
        self.assertEqual([p["id"] for p in wiki.search(self.db, PROJECT)], [page])
        approved = self.decide(reopened, "Approve")
        with self.assertRaises(ValueError):
            self.adopt(parent)
        updated = store.save(self.db, PROJECT, parent, self.draft(approved))
        self.adopt(updated)
        self.assertEqual([r["run"] for r in store.recall(self.db, PROJECT, "carrier mass")], [updated])

    def test_retest_can_recover_from_stale_citation(self):
        p = self.page("Scale", "Measured")
        first = store.save(self.db, PROJECT, None, self.draft(page=wiki.search(self.db, PROJECT)[0]))
        self.adopt(first)
        self.page("Scale", "Recalibrated", previous=p)
        item = self.decide(self.one("Retest"), "Approve")
        second = store.save(self.db, PROJECT, None, self.draft(item))
        self.adopt(second)
        self.assertFalse(store.history(self.db, PROJECT)[0]["outdated"])

    def test_reviewed_successor_replaces_baseline_only_after_adoption(self):
        parent = store.save(self.db, PROJECT, None, self.draft(items="1", limit="2"))
        self.adopt(parent)
        other = store.save(self.db, PROJECT, None, self.draft(items="1", limit="3"))
        self.adopt(other)
        original = self.one("Conflict")
        child = store.save(self.db, PROJECT, parent, self.draft(items="1", limit="3"))
        store.review(self.db, PROJECT, child, "Revise", "Need evidence", ACTOR)
        self.assertIn(original["id"], [q["id"] for q in self.scan()])
        updated = store.save(self.db, PROJECT, child, self.draft(items="1", limit="3"))
        self.adopt(updated)
        self.assertEqual(self.scan(), [])
        store.review(self.db, PROJECT, updated, "Withdraw", "Obsolete", ACTOR)
        self.assertIn("Conflict", [q["kind"] for q in self.scan()])

    def test_upgrade_rebuilds_views_and_preserves_existing_rows(self):
        _, q = self.approve()
        run = store.save(self.db, PROJECT, None, self.draft(q))
        self.adopt(run)
        self.db.executescript("""DROP VIEW edges;
            CREATE VIEW edges AS SELECT '' project,'' src,'' relation,'' dst WHERE 0;
            DROP TABLE review_retry;
            PRAGMA user_version=0;""")
        with closing(store.connect(self.path)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 23)
            self.assertEqual(store.history(db, PROJECT)[0]["id"], run)
            self.assertEqual(loop.queue(db, PROJECT)[q["id"]]["version"], q["version"])
            self.assertEqual(db.execute("SELECT count(*) FROM review_retry").fetchone()[0], 0)
            self.assertTrue(db.execute("SELECT 1 FROM edges WHERE relation='authorized by'").fetchone())
            self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_persistent_retry_is_bounded_and_resets(self):
        loop.schedule(self.db, PROJECT, 1, ACTOR, now=100)
        now = 100
        for index, delay in enumerate((60, 120, 240, 480, 960, 1920, 3600, 3600), 1):
            with closing(store.connect(self.path)) as db, patch.object(loop.time, "time", return_value=now):
                with self.assertLogs(level="ERROR"), patch.object(loop, "findings", side_effect=ValueError):
                    self.assertEqual(loop.tick(db), [PROJECT])
                self.assertEqual(loop.tick(db), [])
                self.assertEqual(self.sql("SELECT attempts,retry_at FROM review_retry"), [(index, now+delay)])
                self.assertEqual(self.sql("SELECT due FROM review_clock"), [(100,)])
            now += delay
        with patch.object(loop.time, "time", return_value=now):
            self.assertEqual(loop.tick(self.db), [])
        self.assertFalse(self.sql("SELECT * FROM review_retry"))
        self.assertEqual(self.sql("SELECT due FROM review_clock"), [(now+3600,)])
        self.assertEqual(self.sql("SELECT count(*) FROM cycle_log WHERE event LIKE 'Scan failed%'"), [(8,)])

    def test_one_shot_signals_partial_failure_and_keeps_healthy_scan(self):
        for project in (PROJECT, OTHER):
            loop.schedule(self.db, project, 1, ACTOR, now=1)
        self.db.execute("""CREATE TRIGGER fail_project BEFORE INSERT ON cycle_log
                           WHEN NEW.event='Scan' AND NEW.project='Synthetic vehicle'
                           BEGIN SELECT RAISE(ABORT,'test fault'); END""")
        proc = subprocess.run([sys.executable, "-B", "review_worker.py"], timeout=15,
                              cwd=Path(loop.__file__).resolve().parents[1], capture_output=True,
                              env=dict(os.environ, BOBNET_HOME=str(self.home)))
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(self.sql("SELECT project FROM cycle_log WHERE event='Scan'"), [(OTHER,)])
        self.assertEqual(self.sql("SELECT project FROM review_retry"), [(PROJECT,)])
