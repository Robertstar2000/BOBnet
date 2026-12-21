# BOBnet Core

BOBnet is a Streamlit prototype for exploring how goals, ethical judgment, technical skills, communication, reflection and replication fit together in an AI assistant inspired by Bob Mills. Its stated mission is to support sentient wellbeing via ethical AI tools. It is a public project experiment—not a biography, identity substitute, autonomous representative, or commercial product.

## Run locally

Use a disposable checkout with no secrets. From the repository root, create and activate a Python virtual environment, then run

```sh
python -m pip install -r requirements.txt
python -m streamlit run main_app.py
```

Choose **Project context** in the sidebar to search descriptions and source paths without running an agent. Start with [the project guide](docs/context.md) for the architecture, memory behavior, design example and proposed improvements. [Project principles, voice, and human boundaries](docs/project-principles.md) gives BOBnet a Bob-approved first-person style, decision process, and oversight limits without turning it into a biography or impersonation. [Status and roadmap](docs/status-and-roadmap.md) separates implemented behavior from simulation and proposals, [field notes](docs/field-notes-from-a-running-agent.md) records what the proposed extensions looked like when run for months on a real workstation, and [AGENTS.md](AGENTS.md) gives contributor rules for humans and AI agents.

## What to expect

The sidebar runs one selected view per Streamlit rerun. Goals and Personality show fixed descriptions. Ethics displays a preset pass message. Skills simulates dispatch. No model inference or background team of agents runs in this flow.

- **Self Improvement** can edit tracked Python source as soon as the view opens. It also logs a reflection and attempts to save it locally. Use a clean working tree and inspect changes with `git diff`.
- **Replication** replaces an existing local replica directory when you click Spawn Replica. Its success message does not establish that a running instance exists. The copy can include sensitive files.
- **Evaluation** inspects source patterns. A high score does not establish task accuracy, ethical compliance or deployment readiness.

Keep this prototype on a trusted machine. Review file writes and access controls before considering shared hosting.

## Verify context

`python -m unittest discover -s tests -v` checks the context index, search and sidebar integration using the standard library. These checks do not require ChromaDB, model credentials or a running Streamlit server.
