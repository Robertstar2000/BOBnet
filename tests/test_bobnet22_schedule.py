"""Real on-disk journals, independent connections and one-shot worker processes."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from threading import Barrier
import time
from unittest.mock import patch

from utils import cognition as loop, memory_store as store
if __package__:
    from .bobnet22_case import ACTOR, Journal, OTHER, PROJECT
else:
    from bobnet22_case import ACTOR, Journal, OTHER, PROJECT


class Schedule(Journal):
    def due(self, project=PROJECT):
        return self.sql("SELECT due FROM review_clock WHERE project=?", project)[0][0]

    def scans(self):
        return self.sql("SELECT project,actor,count FROM cycle_log WHERE event='Scan' ORDER BY id")

    def worker(self):
        root = Path(loop.__file__).resolve().parents[1]
        env = dict(os.environ, BOBNET_HOME=str(self.home), PYTHONDONTWRITEBYTECODE="1")
        env.pop("OPENAI_API_KEY", None)
        env.pop("BOBNET_MODEL", None)
        result = subprocess.run([sys.executable, "-B", "review_worker.py"], cwd=root,
                                env=env, capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_disabled_by_default_invalid_settings_and_off(self):
        self.assertIsNone(loop.scan(self.db, PROJECT, now=100))
        for hours, who in [(2, ACTOR), (-1, ACTOR), (24, " ")]:
            with self.assertRaises(ValueError):
                loop.schedule(self.db, PROJECT, hours, who, now=100)
        self.assertEqual(self.sql("SELECT * FROM review_clock"), [])
        loop.schedule(self.db, PROJECT, 1, ACTOR, now=100)
        loop.schedule(self.db, PROJECT, 0, ACTOR, now=101)
        self.assertIsNone(loop.scan(self.db, PROJECT, now=10000))
        self.worker()
        self.assertEqual(self.scans(), [])
        self.assertEqual(loop.scan(self.db, PROJECT, ACTOR, now=10001), 0)

    def test_exact_boundary_and_manual_reset(self):
        for hours in (1, 6, 24, 168):
            with self.subTest(hours=hours):
                loop.schedule(self.db, PROJECT, hours, ACTOR, now=100)
                self.assertEqual(self.due(), 100)
                self.assertEqual(loop.scan(self.db, PROJECT, now=100), 0)
                self.assertEqual(self.due(), 100 + hours * 3600)
                self.assertEqual(loop.scan(self.db, PROJECT, ACTOR, now=110), 0)
                due = 110 + hours * 3600
                self.assertEqual(self.due(), due)
                self.assertIsNone(loop.scan(self.db, PROJECT, now=due-1))
                self.assertEqual(loop.scan(self.db, PROJECT, now=due), 0)
                self.assertEqual(self.due(), due + hours * 3600)

    def test_real_worker_catches_up_once_preserving_approval_and_isolation(self):
        _, item = self.approve()
        loop.schedule(self.db, PROJECT, 6, ACTOR, now=1)
        loop.schedule(self.db, OTHER, 1, ACTOR, now=int(time.time()) + 86400)
        self.page("B", "Claim: count = ?", project=OTHER)
        before = int(time.time())
        self.worker()
        after = int(time.time())
        due = self.due()
        self.assertTrue(before + 21600 <= due <= after + 21600)
        self.worker()
        self.assertEqual(self.due(), due)
        self.assertEqual(self.scans(), [(PROJECT, ACTOR, 1), (PROJECT, "Scheduled", 1)])
        self.assertEqual(self.sql("SELECT id FROM objectives"), [(item["id"],)])
        self.assertEqual(self.sql("SELECT id,action FROM rulings"), [(item["version"], "Approve")])
        self.assertEqual(self.sql("SELECT count(*) FROM runs"), [(0,)])
        self.assertEqual(self.sql("PRAGMA foreign_key_check"), [])

    def test_two_connections_claim_one_interval(self):
        self.page("Mass", "Claim: mass = ?")
        loop.schedule(self.db, PROJECT, 1, ACTOR, now=100)
        gate = Barrier(2, timeout=10)

        def compete():
            with closing(store.connect(self.path)) as db:
                gate.wait()
                return loop.scan(db, PROJECT, now=100)

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(compete) for _ in range(2)]
            self.assertCountEqual([job.result(timeout=20) for job in jobs], [1, None])
        self.assertEqual(self.scans(), [(PROJECT, "Scheduled", 1)])
        self.assertEqual(self.due(), 3700)

    def test_abort_after_objective_insert_then_retry_from_new_process(self):
        self.page("Mass", "Claim: mass = ?")
        loop.schedule(self.db, PROJECT, 1, ACTOR, now=100)
        # Only this test connection sees the late fault. It fires before commit.
        self.db.execute("""CREATE TEMP TRIGGER abort_clock BEFORE UPDATE OF due ON review_clock
                           BEGIN SELECT RAISE(ABORT,'injected clock write fault'); END""")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "injected clock write fault"):
            loop.scan(self.db, PROJECT, now=100)
        self.assertEqual(self.scans(), [])
        self.assertEqual(self.sql("SELECT count(*) FROM objectives"), [(0,)])
        self.assertEqual(self.due(), 100)
        self.worker()
        self.assertEqual(self.scans(), [(PROJECT, "Scheduled", 1)])
        self.assertEqual(self.sql("SELECT active FROM objectives"), [(1,)])
        self.assertGreater(self.due(), 100)

    def test_tick_runs_only_due_enabled_projects(self):
        for name, hours, start in ((PROJECT, 1, 1), (OTHER, 24, 100), ("Off", 0, 0), ("Later", 6, 101)):
            loop.schedule(self.db, name, hours, ACTOR, now=start)
        with patch.object(loop.time, "time", return_value=100):
            loop.tick(self.db)
            loop.tick(self.db)
        self.assertCountEqual(self.scans(), [(PROJECT, "Scheduled", 0), (OTHER, "Scheduled", 0)])
        self.assertEqual((self.due(), self.due(OTHER)), (3700, 86500))
