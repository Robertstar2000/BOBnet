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

This is a local single-user assistant. See docs/context.md for current behavior.
Model drafting requires consent. A human reviewer controls lesson adoption and export.
Never reintroduce automatic source edits, unrestricted directory copying or simulated success.

Do not describe simulated behavior as implemented capability in code, docs,
or commit messages. Label proposals as proposals.

## Safety boundaries

- Work in a disposable checkout with no secrets. Never commit credentials,
  API keys, personal reflections, `logs/`, `replica_instance/`, or local
  environment files; `.gitignore` covers the common cases but is not a
  substitute for checking `git status`.
- Do not add shared hosting, external posting, or autonomous file writes
  without an explicit approval gate, an audit record, and a rollback path.
  The model adapter only receives reviewed context. Keep secrets out of prompts.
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

Install requirements.txt for the Streamlit interface test. Core tests use the
standard library. Run against temporary journals with synthetic data. Keep project
boundaries, historical citations, invalidation and explicit consent covered by tests.

## Conventions

Agent views expose async run() in agents/ and are registered in main_app.py.
SQLite lives under BOBNET_HOME or ~/.bobnet. Never commit a journal. Schema and
graph queries live in utils/wiki.py and review transactions in utils/memory_store.py.
