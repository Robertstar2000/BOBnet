# Working in BOBnet

Context for human and AI contributors. Read [docs/context.md](docs/context.md)
before changing behavior; it is the source of truth for what each view
actually does today. [docs/project-principles.md](docs/project-principles.md)
states the public project purpose, Bob-approved draft voice, decision principles,
human oversight, and representation boundary.

## What this repository is

A Streamlit prototype exploring how goals, ethical judgment, skills,
personality, self-improvement, and replication might fit together in an
assistant inspired by Bob Mills. The stated mission is to support sentient
wellbeing via ethical AI tools.

It is a prototype, not a deployed agent system:

- No model inference runs in the current flow. Goals, Ethics, and Personality
  display fixed text; Skills simulates dispatch and returns a receipt string.
- Ethics shows a preset `PASSED`. No proposed action is evaluated.
- Self Improvement can rewrite tracked source (`agents/skills_agent.py`),
  append to `logs/system.log`, and store a reflection in ChromaDB as soon as
  the view opens. Its 85% success rate is hard-coded, not measured.
- Replication copies the working directory to `replica_instance/` after two
  source-phrase checks. No container or running instance is created, and the
  copy can include `.git`, environment files, and private data.
- `evaluate_system.py` scores source-code patterns (up to 10.0). A high score
  does not establish task accuracy, ethical compliance, or deployment
  readiness.

Do not describe simulated behavior as implemented capability in code, docs,
or commit messages. Label proposals as proposals.

## Safety boundaries

- Work in a disposable checkout with no secrets. Never commit credentials,
  API keys, personal reflections, `logs/`, `replica_instance/`, or local
  environment files; `.gitignore` covers the common cases but is not a
  substitute for checking `git status`.
- Do not add shared hosting, external posting, or autonomous file writes
  without an explicit approval gate, an audit record, and a rollback path.
  `utils/api_dispatcher.py` currently only prints and returns a queued
  status; keep sensitive text out of it.
- Before sharing a replica or any packaged copy, inspect the manifest
  against the actual files and remove Git history and private data.

## Keeping context current

When you change an agent or view, update all three in the same change:

1. The entry in `utils/project_context.py` (the searchable Project context
   view in the app).
2. The matching row and prose in `docs/context.md`.
3. `tests/test_context.py` if the dispatch table, search behavior, or
   sidebar integration changes.

Run the context tests before committing:

```sh
python -m unittest discover -s tests -v
```

These tests use only the standard library; they do not need ChromaDB, model
credentials, or a running Streamlit server. Note that importing the agent
modules in the app initializes the ChromaDB client, so the read-only context
view is read-only in behavior, not in import side effects.

## Conventions

- Agent views live in `agents/`, each exposing an async `run()` mapped from
  the sidebar names in `main_app.py`. Views do not pass results to each
  other automatically; a handoff between agents is a proposed extension
  (see the worked example in `docs/context.md`), not current behavior.
- Persistence is split: `logs/system.log` (append-only text),
  `logs/chroma_memory` (ChromaDB collection `bobnet`, three results per
  search), and `shared_memory.json` (currently `{}` and not read or written
  by the agent path). A stored reflection records a claim, not a measurement.
- Memory IDs use Python's built-in `hash()`, which can differ between
  processes, so identical content may be stored more than once across
  restarts. Fix this before relying on deduplication.
