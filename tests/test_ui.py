import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

try:
    from streamlit.testing.v1 import AppTest
except ImportError:
    AppTest = None


@unittest.skipUnless(AppTest, "Install requirements.txt for Streamlit testing")
class Interface(unittest.TestCase):
    def test_complete_session(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, BOBNET_HOME=tmp):
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "main_app.py")).run()
            def view(name):
                app.sidebar.radio[0].set_value(name).run()
                self.assertFalse(app.exception)
            def submit():
                app.button[0].click().run()
                self.assertFalse(app.exception)
                self.assertFalse(app.error)
            app.checkbox[0].check().run()
            submit()
            view("Skills")
            app.checkbox[1].check()
            submit()
            self.assertIn("FAIL", str([t.value for t in app.text]))
            view("Self Improvement")
            app.text_input[0].set_value("Reviewer")
            app.text_area[0].set_value("Reduce bracket mass")
            submit()
            view("Goals")
            app.selectbox[0].set_value(1).run()
            app.text_area[4].set_value("6,4")
            submit()
            view("Skills")
            app.checkbox[1].check()
            submit()
            self.assertIn("Reduce bracket mass", str([t.value for t in app.text]))
            view("Self Improvement")
            app.radio[0].set_value("Adopt")
            app.text_input[0].set_value("Reviewer")
            app.text_area[0].set_value("Check fixture mass")
            submit()
            view("Wiki and graph")
            self.assertIn("Check fixture mass", [x.value for x in app.text])
            app.text_input[1].set_value("Fixture notes")
            app.text_area[0].set_value("Engineering draft")
            app.text_input[2].set_value("Drawing A")
            app.text_input[3].set_value("Engineer")
            submit()
            self.assertIn("Engineering draft", [x.value for x in app.text])
            view("Replication")
            app.checkbox[0].check().run()
            self.assertEqual(len(app.get("download_button")),1)
            view("Goals")
            app.checkbox[0].check().run()
            submit()
            view("Skills")
            self.assertIn("R2 · Check fixture mass", [x.value for x in app.text])
            app.checkbox[1].check()
            submit()
            view("Self Improvement")
            app.selectbox[1].set_value("Helpful")
            app.text_input[0].set_value("Reviewer")
            app.text_area[0].set_value("Adjust mass")
            submit()
            self.assertTrue(any("Helpful" in t.value for t in app.text))
            for name in ("Ethics", "Personality", "Project context"):
                view(name)

    def test_learning_objective_handoff(self):
        from utils import memory_store as store, wiki
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, BOBNET_HOME=tmp):
            db = store.connect()
            wiki.write(db,"Default","Plate","Claim: thickness (mm) = ?","Spec","Engineer")
            db.close()
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "main_app.py")).run()
            app.sidebar.radio[0].set_value("Knowledge review").run()
            app.text_input[0].set_value("Engineer").run()
            next(b for b in app.button if b.label=="Scan now").click().run()
            self.assertFalse(app.exception)
            app.text_area[0].set_value("Measure the sample")
            next(b for b in app.button if b.label=="Record decision").click().run()
            self.assertFalse(app.exception)
            app.sidebar.radio[0].set_value("Goals").run()
            app.selectbox[1].set_value(1).run()
            self.assertEqual(app.text_area[0].value,"Establish thickness (mm)")

    def test_scoped_gap_ruling_graph_and_revoked_parent(self):
        from utils import cognition as loop, memory_store as store, wiki, agent_manager
        from contextlib import closing

        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, BOBNET_HOME=tmp):
            project = "Default"
            with closing(store.connect()) as db:
                wiki.write(db, project, "Requirements", "Variant: A\nRequire: dry mass", "Spec", "Lee")
                loop.scan(db, project, "Lee")
                ident, = loop.queue(db, project)
                loop.decide(db, project, ident, None, "Approve", "Lee", "Get scale reading")
                q = loop.queue(db, project)[ident]
                ctx = agent_manager.prepare(q["goal"], q["test"], "Spec", "Check", "", "", [])
                ctx["objective"] = dict(id=ident, version=q["version"])
                run = store.save(db, project, None, agent_manager.run(ctx, "", True))
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "main_app.py")).run()
            app.sidebar.radio[0].set_value("Wiki and graph").run()
            trace = next(w for w in app.selectbox if w.label == "Trace from")
            trace.set_value(f"V{q['version']}").run()
            self.assertFalse(app.exception)
            self.assertIn(f"V{q['version']} · Q{ident} Approve", [w.value for w in app.text])
            app.sidebar.radio[0].set_value("Goals").run()
            app.selectbox[0].set_value(run).run()
            self.assertFalse(app.exception)
            self.assertTrue(any("current approval" in w.value for w in app.caption))
            with closing(store.connect()) as db:
                loop.decide(db, project, ident, q["version"], "Reopen", "Lee", "New review")
            app.run()
            self.assertFalse(app.exception)
            self.assertTrue(any("renewed approval" in w.value for w in app.warning))
            self.assertFalse(any(w.label == "Prepare for review" for w in app.button))
