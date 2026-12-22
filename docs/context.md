# How BOBnet 2.0 works

[main_app.py](../main_app.py) selects a Streamlit view. The views share a pending snapshot in session state and a permanent SQLite journal. The workflow borrows staged review, evidence links and revision tracking from the public [Master-Developer](https://github.com/Robertstar2000/Master-Developer) design. No external application is connected.

| View | Implementation | Handoff |
| --- | --- | --- |
| Goals | [goals_agent.py](../agents/goals_agent.py) | Prepares an unsaved task, optionally from a parent revision, with acceptance test, source, impact, a wiki page and up to three prior lessons. |
| Wiki and graph | [wiki_agent.py](../agents/wiki_agent.py) | Searches current pages, saves linked revisions and traces historical dependencies. |
| Ethics | [ethics_agent.py](../agents/ethics_agent.py) | Displays impact and supplies the approval controls used in Skills. The human makes the judgment. |
| Skills | [skills_agent.py](../agents/skills_agent.py) | Runs a local checklist or optional OpenAI draft, checks the result and saves the approved run request and its output. |
| Personality | [personality_agent.py](../agents/personality_agent.py) | Displays the model instructions for plain language, uncertainty and human ownership. |
| Self Improvement | [self_improvement_agent.py](../agents/self_improvement_agent.py) | Compares revisions and records decisions. Only Adopt adds a lesson to the wiki. No source edits occur. |
| Replication | [replication_agent.py](../agents/replication_agent.py) | Previews a limited JSON package for a current adopted run. Downloads require confirmation. No directory copy, deployment or posting occurs. |
| Project context | [project_context.py](../utils/project_context.py) | Searches the public guide without reading the private journal. |

## SQLite graph and wiki

[Storage](../utils/memory_store.py) opens a local database. [Wiki schema](../utils/wiki.py) creates the page and link tables and exposes nodes, edges, current_pages and outdated as SQL views. Every write uses a transaction. A stale page edit is rejected if the expected prior version differs.

- R identifies a saved run. A revision points back to its parent. A citation pins one exact page version. A learned lesson points to the decision that supplied it.
- D identifies an append-only review with reviewer, time, decision and note. The latest decision controls eligibility.
- P identifies a page version with a title, text, author and source. A generated lesson points to its adopting decision. Manual pages can link to other current pages.
- The diagram follows both incoming and outgoing edges for one to four hops using a recursive SQLite query. It shows up to 80 links. The table lists all links within the selected neighborhood. Select a node to inspect its record.

Choose a starting version to restore earlier manual content as a new revision. Archiving keeps the old records. A changed page or superseded decision marks dependent links, citations and learned results outdated. This propagates through dependent decisions and lesson pages. A revision link alone preserves history without invalidating a new check. Relink stale manual pages to current sources and rerun affected tasks. To undo adoption, record Withdraw. Previously downloaded files cannot be recalled.

Search uses case-insensitive terms. Recall ranks current adopted notes by shared words of at least three characters with the new goal, breaking ties by newest run. Manual pages require explicit selection. The full selected page and retrieved review notes are visible before sending. No vector service, background synchronization or cross-project search is used.

## Validation and consent

[The workflow](../utils/agent_manager.py) uses exact rational arithmetic for up to 100 decimal quantities. Limits and quantities must use the same units. Enter an optional comma-separated list of required phrases to check the answer. Checks test presence, not semantic truth. Without a budget or phrases, only nonempty output is tested. The acceptance test remains a human responsibility.

[Model access](../utils/api_dispatcher.py) sends instructions and the prepared context in one request after explicit consent. It requests no tools and disables response storage in the payload. Provider policies and usage charges still apply. Errors do not generate a substitute success. Only saved runs appear in the journal. Failed calls may reach the provider without creating a local run.

The project journal is local and single-user. Reviewer names are self-reported. There is no authentication, automatic policy certification, executable model output or autonomous retraining. With the application stopped, restore a backup by replacing the journal directory with its saved copy after preserving current data separately.

See [field notes](field-notes-from-a-running-agent.md) for observations from a separate system and [project principles](project-principles.md) for the approved voice and boundaries.
