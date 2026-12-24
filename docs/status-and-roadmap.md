# BOBnet 2.3 status

The first working loop covers goal preparation, a human decision about permission, optional model drafting, deterministic checks, versioned feedback, SQLite graph traversal and reviewed JSON export.

Scheduled local knowledge reviews detect structured discrepancies and propose human-reviewed work. No external research runs automatically.

Version 2.3 adds variant-specific checks, explicit required properties, review of ambiguous revisions, persistent retry delays and graph links to objective approvals. Regression cases use synthetic local journals, injected SQLite failures and Streamlit sessions. See [review rules](context.md#periodic-knowledge-review) for operating limits.

## What still needs evidence

- Run the model adapter with a configured account before relying on its answers. Tests use synthetic provider responses.
- Compare proposed answers against independent reference cases. The current pass count covers configured checks only. It cannot estimate overall intelligence or engineering reliability.
- Measure retrieval quality as the wiki grows. Ranking combines lexical matches, wiki links and human feedback. It can miss synonyms and retrieve irrelevant notes.
- Evaluate multi-user isolation, identity verification and data retention before considering any shared deployment. The supported environment is one trusted local user.

## Scope of improvement

Review notes can change future drafts. The program neither changes model weights nor rewrites its own code. Each reviewer can inspect a parent, record a correction and rerun. A downloaded record is a draft and cannot start a service.

The [earlier roadmap](https://github.com/Robertstar2000/BOBnet/blob/298d63f984c6ef7719312725d53fda84cda61cb7/docs/status-and-roadmap.md) and [field notes](field-notes-from-a-running-agent.md) preserve the original motivation and examples from a separate system.
