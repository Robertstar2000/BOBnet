"""Regression coverage for the 2.3 review rules and worker failure isolation."""
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from unittest.mock import patch

from utils import cognition as loop, memory_store as store
if __package__:
    from .bobnet22_case import ACTOR, Journal, OTHER, PROJECT
else:
    from bobnet22_case import ACTOR, Journal, OTHER, PROJECT


class ReviewPolicy(Journal):
    def test_variant_only_in_source_should_prompt_for_scope(self):
        self.page("Version A / 2029", "Claim: probes per vehicle = 3", source="A precursor")
        self.page("Version B / 2031", "Claim: probes per vehicle = 7", source="B main")
        items = self.scan()
        self.assertNotIn("Conflict", [q["kind"] for q in items],
                         "Different variants were grouped under the bare property key")
        self.assertTrue(any(q["kind"] == "Scope" for q in items))

    def test_revision_in_prose_should_prompt_for_lineage(self):
        self.page("Drawing rev 1", "Claim: probe length = 200 mm")
        self.page("Drawing rev 2", "Supersedes Drawing rev 1.\nClaim: probe length = 298 mm")
        items = self.scan()
        self.assertNotIn("Conflict", [q["kind"] for q in items],
                         "A prose supersession statement left both sources current")
        self.assertTrue(any(q["kind"] == "Scope" for q in items))

    def test_one_known_and_one_unknown_should_request_source_completion(self):
        self.page("Control", "Claim: mass = 2 kg")
        self.page("Incomplete", "Claim: mass = ?")
        items = self.scan()
        self.assertEqual([q["kind"] for q in items], ["Incomplete source"],
                         "A known value exists, but the goal asks to establish mass")

    def test_pending_child_should_not_remove_adopted_budget_conflict(self):
        parent = store.save(self.db, PROJECT, None, self.draft(items="1", limit="2"))
        self.adopt(parent)
        second = store.save(self.db, PROJECT, None, self.draft(items="1", limit="3"))
        self.adopt(second)
        q = self.one("Conflict")
        child = store.save(self.db, PROJECT, parent, self.draft(items="1", limit="3"))
        self.assertIsNone(store.history(self.db, PROJECT)[0]["verdict"])
        self.assertIn(parent, [m["run"] for m in store.recall(self.db, PROJECT, "Carrier")])
        during = [i["id"] for i in self.scan() if i["kind"] == "Conflict"]
        store.review(self.db, PROJECT, child, "Withdraw", "Cancel pending change", ACTOR)
        restored = self.one("Conflict")
        self.assertEqual(restored["evidence"], q["evidence"])
        self.assertEqual(during, [q["id"]],
                         f"Pending child removed conflict Q{q['id']}, withdrawal produced Q{restored['id']}")

    def test_reopened_objective_should_require_fresh_review_before_adoption(self):
        _, q = self.approve()
        run = store.save(self.db, PROJECT, None, self.draft(q))
        self.decide(q, "Reopen")
        with self.assertRaisesRegex(ValueError, "Objective changed"):
            loop.validate(self.db, PROJECT, store.history(self.db, PROJECT)[0]["data"])
        try:
            self.adopt(run)
        except ValueError:
            self.assertEqual(self.sql("SELECT count(*) FROM reviews"), [(0,)])
            self.assertEqual(self.sql("SELECT count(*) FROM pages WHERE origin IS NOT NULL"), [(0,)])
            return
        recalled = store.recall(self.db, PROJECT, "carrier mass")
        self.fail(f"Adoption after reopen succeeded, recalled run IDs: {[m['run'] for m in recalled]}")

    def test_revised_objective_evidence_should_suspend_recall(self):
        p, q = self.approve()
        run = store.save(self.db, PROJECT, None, self.draft(q))
        self.adopt(run)
        self.assertEqual([m["run"] for m in store.recall(self.db, PROJECT, "carrier mass")], [run])
        self.page("Carrier", "Claim: carrier mass = 2 kg", previous=p)
        self.assertEqual(self.scan(), [])
        self.assertEqual(self.sql("SELECT active FROM objectives WHERE id=?", q["id"]), [(0,)])
        self.assertEqual([m["run"] for m in store.recall(self.db, PROJECT, "carrier mass")], [],
                         "The objective retired, but the lesson was still eligible without a direct citation")

    def test_one_project_failure_should_not_interrupt_tick(self):
        for project in (PROJECT, OTHER):
            loop.schedule(self.db, project, 1, ACTOR, now=1)
        # Fail the first attempted scan regardless of SQLite row ordering.
        attempts = []
        def first(project):
            attempts.append(project)
            return int(len(attempts) == 1)
        self.db.create_function("fail_first", 1, first)
        self.db.execute("""CREATE TEMP TRIGGER project_fault BEFORE INSERT ON cycle_log
                           WHEN NEW.event='Scan' AND fail_first(NEW.project)
                           BEGIN SELECT RAISE(ABORT,'injected project failure'); END""")
        escaped = None
        with self.assertLogs(level="ERROR"), patch.object(loop.time, "time", return_value=100):
            try:
                loop.tick(self.db)
            except sqlite3.IntegrityError as exc:
                self.assertIn("injected project failure", str(exc))
                escaped = str(exc)
        self.assertTrue(attempts)
        other = ({PROJECT, OTHER} - {attempts[0]}).pop()
        done = self.sql("SELECT project FROM cycle_log WHERE event='Scan'")
        self.assertEqual((done, escaped), ([(other,)], None),
                         f"attempted={attempts}, completed={done}, escaped={escaped}")
        self.assertEqual(self.sql("SELECT due FROM review_clock WHERE project=?", attempts[0]), [(1,)])

    def test_watch_process_should_survive_a_project_write_error(self):
        # Permanent trigger only inside this disposable journal, visible to the child.
        loop.schedule(self.db, PROJECT, 1, ACTOR, now=1)
        loop.schedule(self.db, OTHER, 1, ACTOR, now=1)
        self.db.execute("""CREATE TRIGGER simulate_write_fault BEFORE INSERT ON cycle_log
                           WHEN NEW.event='Scan' AND NEW.project='Synthetic vehicle'
                           BEGIN SELECT RAISE(ABORT,'injected project failure'); END""")
        root = Path(loop.__file__).resolve().parents[1]
        env = dict(os.environ, BOBNET_HOME=str(self.home))
        env.pop("OPENAI_API_KEY", None)
        env.pop("BOBNET_MODEL", None)
        with subprocess.Popen([sys.executable, "-B", "review_worker.py", "--watch"],
                              cwd=root, env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True) as child:
            try:
                _, stderr = child.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.communicate()
                self.assertEqual(self.sql("SELECT project FROM cycle_log WHERE event='Scan'"),
                                 [(OTHER,)])
            else:
                self.fail(f"Watcher exited during first poll, code={child.returncode}\n{stderr}")
