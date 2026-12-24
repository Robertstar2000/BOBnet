"""Objective handoff and review guards. No model or Streamlit required."""
from contextlib import closing
from unittest.mock import patch

from utils import cognition as loop, memory_store as store, wiki
if __package__:
    from .bobnet22_case import ACTOR, Journal, OTHER, PROJECT
else:
    from bobnet22_case import ACTOR, Journal, OTHER, PROJECT


class Approval(Journal):
    def test_pending_dismissed_or_wrong_project_never_authorizes_save(self):
        self.page("Carrier", "Claim: carrier mass = ?")
        q = self.one("Gap")
        with self.assertRaisesRegex(ValueError, "Objective changed"):
            store.save(self.db, PROJECT, None, self.draft(q))
        dismissed = self.decide(q, "Dismiss")
        self.assertEqual(self.one("Gap")["action"], "Dismiss")
        with self.assertRaises(ValueError):
            self.decide(dismissed, "Approve")
        with self.assertRaisesRegex(ValueError, "Objective changed"):
            store.save(self.db, PROJECT, None, self.draft(dismissed))
        approved = self.decide(self.decide(dismissed, "Reopen"), "Approve")
        with self.assertRaisesRegex(ValueError, "Objective changed"):
            store.save(self.db, OTHER, None, self.draft(approved))
        self.assertEqual(self.sql("SELECT count(*) FROM runs"), [(0,)])

    def test_stale_decision_and_invalid_rulings_are_atomic(self):
        self.page("Carrier", "Claim: carrier mass = ?")
        q = self.one("Gap")
        for project, action, actor, note in [
            (PROJECT, "Approve", " ", "test"), (PROJECT, "Dismiss", ACTOR, " "),
            (PROJECT, "Resolve", ACTOR, "test"), (PROJECT, "Reopen", ACTOR, "test"),
            (OTHER, "Approve", ACTOR, "test"), (PROJECT, "Execute", ACTOR, "test")
        ]:
            with self.subTest(action=action, project=project), self.assertRaises(ValueError):
                loop.decide(self.db, project, q["id"], None, action, actor, note)
        self.decide(q, "Approve")
        with self.assertRaisesRegex(ValueError, "Evidence or decision changed"):
            self.decide(q, "Dismiss")
        self.assertEqual(self.sql("SELECT action,actor FROM rulings"), [("Approve", ACTOR)])

    def test_rescan_preserves_approval_then_reopen_blocks_old_version(self):
        _, q = self.approve()
        prepared = self.draft(q)
        self.assertEqual(self.one("Gap")["version"], q["version"])
        loop.validate(self.db, PROJECT, prepared)
        first = store.save(self.db, PROJECT, None, prepared)
        current = self.decide(q, "Reopen")
        with self.assertRaisesRegex(ValueError, "Objective changed"):
            loop.validate(self.db, PROJECT, prepared)
        renewed = self.decide(current, "Approve")
        self.assertNotEqual(renewed["version"], q["version"])
        with self.assertRaisesRegex(ValueError, "Objective changed"):
            store.save(self.db, PROJECT, None, prepared)
        self.assertEqual(self.sql("SELECT id FROM runs"), [(first,)])
        second = store.save(self.db, PROJECT, None, self.draft(renewed))
        self.assertNotEqual(first, second)
        self.assertEqual(self.sql("SELECT action FROM rulings ORDER BY id"),
                         [("Approve",), ("Reopen",), ("Approve",)])

    def test_other_connection_revises_same_text_before_save(self):
        p, q = self.approve()
        draft = self.draft(q)
        loop.validate(self.db, PROJECT, draft)
        with closing(store.connect(self.path)) as other:
            wiki.write(other, PROJECT, "Carrier", "Claim: carrier mass = ?",
                       "New measurement plan", ACTOR, previous=p)
        self.assertIn(q["id"], loop.queue(self.db, PROJECT))
        self.assertFalse(loop.queue(self.db, PROJECT, fresh=True))
        with self.assertRaisesRegex(ValueError, "Objective changed"):
            store.save(self.db, PROJECT, None, draft)
        with self.assertRaisesRegex(ValueError, "Evidence or decision changed"):
            self.decide(q, "Reopen")
        self.assertEqual(self.sql("SELECT count(*) FROM runs"), [(0,)])
        new = self.one("Gap")
        self.assertNotEqual(new["id"], q["id"])
        self.assertIsNone(new["action"])
        self.assertEqual(self.sql("SELECT active FROM objectives WHERE id=?", q["id"]), [(0,)])

    def test_archive_breaks_prepared_task_without_rescan(self):
        p, q = self.approve()
        draft = self.draft(q)
        self.page("Carrier", "Archived", previous=p, archive=True)
        with self.assertRaisesRegex(ValueError, "Objective changed"):
            loop.validate(self.db, PROJECT, draft)
        with self.assertRaisesRegex(ValueError, "Objective changed"):
            store.save(self.db, PROJECT, None, draft)
        self.assertEqual(self.scan(), [])
        self.assertEqual(self.sql("SELECT count(*) FROM runs"), [(0,)])

    def test_manual_citation_change_blocks_save_independent_of_approval(self):
        _, q = self.approve()
        p = self.page("Scale", "Scale 1")
        draft = self.draft(q, page=wiki.search(self.db, PROJECT, "Scale")[0])
        self.page("Scale", "Scale 2", previous=p)
        loop.validate(self.db, PROJECT, draft)
        with self.assertRaisesRegex(ValueError, "Wiki source changed"):
            store.save(self.db, PROJECT, None, draft)

    def test_approved_objective_does_not_supply_run_or_model_consent(self):
        from utils import agent_manager, api_dispatcher
        _, q = self.approve()
        ctx = agent_manager.prepare(q["goal"], q["test"], "Spec", "Review", "", "", [])
        ctx["objective"] = {"id": q["id"], "version": q["version"]}
        loop.validate(self.db, PROJECT, ctx)
        with patch.object(api_dispatcher, "draft", side_effect=AssertionError("network")) as send:
            for allowed, online in [(False, False), (False, True), (True, True)]:
                with self.subTest(allowed=allowed, online=online), self.assertRaises(ValueError):
                    agent_manager.run(ctx, "", allowed, online=online, consent=False)
            send.assert_not_called()
        self.assertEqual(self.sql("SELECT count(*) FROM runs"), [(0,)])
