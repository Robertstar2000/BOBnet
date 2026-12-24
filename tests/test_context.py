import ast
import runpy
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

from utils.project_context import AGENTS, find_agents, render_context


class ContextTests(unittest.TestCase):
    def test_index_matches_dispatch_and_sources(self):
        tree = ast.parse(Path("main_app.py").read_text())
        tabs = next(n.value for n in tree.body if isinstance(n, ast.Assign)
                    and n.targets[0].id == "tabs")
        self.assertEqual([k.value for k in tabs.keys], list(AGENTS))
        for name, handler in zip(tabs.keys, tabs.values):
            path = AGENTS[name.value][0]
            self.assertEqual(path, f"agents/{handler.value.id}.py")
            module = ast.parse(Path(path).read_text())
            self.assertTrue(any(isinstance(n, ast.AsyncFunctionDef)
                                and n.name == handler.attr for n in module.body))

    def test_search(self):
        self.assertEqual(len(list(find_agents(" "))), 8)
        self.assertEqual([r[0] for r in find_agents("SQLite versions")],
                         ["Wiki and graph"])
        self.assertEqual([r[0] for r in find_agents("memory")], ["Self Improvement"])
        self.assertEqual([r[0] for r in find_agents("retry variant")], ["Knowledge review"])
        self.assertEqual([r[0] for r in find_agents("variant revision")], ["Wiki and graph"])
        self.assertEqual(list(find_agents("unrelated-query")), [])

    def test_no_results(self):
        ui = Mock()
        ui.text_input.return_value = "unrelated-query"
        render_context(ui)
        ui.info.assert_called_once()
        ui.subheader.assert_not_called()

    def test_read_only_sidebar(self):
        ui, agents = Mock(), Mock()
        ui.session_state = {"project": "Default"}
        ui.sidebar.radio.return_value = "Project context"
        ui.text_input.return_value = ""
        handlers = []
        for path, *_ in AGENTS.values():
            handler = AsyncMock()
            getattr(agents, Path(path).stem).run = handler
            handlers.append(handler)
        with patch.dict(sys.modules, {"streamlit": ui, "agents": agents}):
            runpy.run_path("main_app.py")
        self.assertIn("Project context", ui.sidebar.radio.call_args.args[1])
        self.assertEqual(ui.subheader.call_count, 8)
        for handler in handlers:
            handler.assert_not_called()
