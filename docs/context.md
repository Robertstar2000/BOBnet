# How BOBnet 2.2 works

[main_app.py](../main_app.py) selects a Streamlit view. The views share a pending snapshot in session state and a permanent SQLite journal. The workflow borrows staged review, evidence links and revision tracking from the public [Master-Developer](https://github.com/Robertstar2000/Master-Developer) design. No external application is connected.

| View | Implementation | Handoff |
| --- | --- | --- |
| Goals | [goals_agent.py](../agents/goals_agent.py) | Prepares an approved learning objective or an unsaved task, optionally from a parent revision, with acceptance test, source, impact, a wiki page and up to three ranked prior lessons. |
| Knowledge review | [cognitive_agent.py](../agents/cognitive_agent.py) | Schedules local scans, displays evidence and records human decisions. |
| Wiki and graph | [wiki_agent.py](../agents/wiki_agent.py) | Searches current pages, shows resolution pages, saves linked revisions and traces dependencies and active feedback links. |
| Ethics | [ethics_agent.py](../agents/ethics_agent.py) | Displays impact and supplies the approval controls used in Skills. The human makes the judgment. |
| Skills | [skills_agent.py](../agents/skills_agent.py) | Validates objective approval and explains retrieval and budget options. Runs a local assessment or optional OpenAI draft, checks the result and saves the approved run request and its output. |
| Personality | [personality_agent.py](../agents/personality_agent.py) | Displays the model instructions for plain language, uncertainty and human ownership. |
| Self Improvement | [self_improvement_agent.py](../agents/self_improvement_agent.py) | Compares revisions, rates lessons and records decisions. Only Adopt adds a lesson to the wiki. No source edits occur. |
| Replication | [replication_agent.py](../agents/replication_agent.py) | Previews a limited JSON package for a current adopted run. Downloads require confirmation. No directory copy, deployment or posting occurs. |
| Project context | [project_context.py](../utils/project_context.py) | Searches the public guide without reading the private journal. |

## SQLite graph and wiki

[Storage](../utils/memory_store.py) opens a local database. [Wiki schema](../utils/wiki.py) creates the page and link tables and exposes nodes, edges, current_pages and outdated as SQL views. Every write uses a transaction. A stale page edit is rejected if the expected prior version differs.

- R identifies a saved run. A revision points back to its parent. A citation pins one exact page version. A learned lesson points to the decision that supplied it.
- D identifies an append-only review with reviewer, time, decision and note. The latest decision controls eligibility.
- P identifies a page version with a title, text, author and source. A generated lesson points to its adopting decision. Manual pages can link to other current pages.
- The diagram follows both incoming and outgoing edges for one to four hops using a recursive SQLite query. It shows up to 80 links. The table lists all links within the selected neighborhood. Select a node to inspect its record.

Choose a starting version to restore earlier manual content as a new revision. Archiving keeps the old records. A changed page or superseded decision marks dependent links, citations and learned results outdated. This propagates through dependent decisions and lesson pages. A revision link alone preserves history without invalidating a new check. Relink stale manual pages to current sources and rerun affected tasks. To undo adoption, record Withdraw. Previously downloaded files cannot be recalled.

## Learning from review

[The learning engine](../utils/learning.py) runs when a user prepares a task and when a reviewer saves a decision. It updates retrieval from the local journal without a background process or weight training.

1. Start with current adopted lessons from this project. Count distinct matching words between the goal and each earlier goal plus its review note. Ignore words shorter than three characters and a small stop list.
2. Follow outgoing wiki links up to two hops from the optional selected page. A direct lesson citation adds three points, one hop adds two and two hops add one. A candidate needs a word match or a link.
3. For H helpful and U unhelpful votes, add `2 × (H − U) / (H + U + 2)`. Unrated adds nothing. Keep up to three positive scores, breaking ties by latest run ID. This is a relevance heuristic, not a reliability estimate.
4. Review the exact snapshot before use. Skills shows supporting terms, link distance and feedback counts. It identifies budget shortfalls, candidate adjustments and missing reserve. Confirm that an item is adjustable and the units match. No allocation changes automatically.
5. A reviewer can rate only lessons included in that saved run. The latest Adopt or Revise decision supplies that run's votes. Withdrawal, replacement or stale evidence removes old influence. The graph shows active votes between decisions. Decision history preserves prior ratings. A change to the prepared lesson snapshot requires a refresh before saving.

A lesson can be relevant and incorrect. Verify the underlying evidence independently. A missing lesson may reflect wording differences or low ranking. The system does not infer truth from adoption or test arbitrary prose for contradictions.

## Validation and consent

[The workflow](../utils/agent_manager.py) uses exact rational arithmetic for up to 100 decimal quantities. Limits and quantities must use the same units. Enter an optional comma-separated list of required phrases to check the answer. Checks test presence, not semantic truth. Without a budget or phrases, only nonempty output is tested. The acceptance test remains a human responsibility.

[Model access](../utils/api_dispatcher.py) sends instructions and the prepared context in one request after explicit consent. It requests no tools and disables response storage in the payload. Provider policies and usage charges still apply. Errors do not generate a substitute success. Only saved runs appear in the journal. Failed calls may reach the provider without creating a local run.

The project journal is local and single-user. Reviewer names are self-reported. There is no authentication, automatic policy certification, executable model output or autonomous retraining. With the application stopped, restore a backup by replacing the journal directory with its saved copy after preserving current data separately.

See [field notes](field-notes-from-a-running-agent.md) for observations from a separate system and [project principles](project-principles.md) for the approved voice and boundaries.

## Periodic knowledge review

[The review engine](../utils/cognition.py) adds four SQLite tables for project schedules, cycle logs, proposed objectives and append-only decisions. Reviews start disabled. Interval choices are one hour, six hours, one day and one week. Enabling a schedule makes its first scan immediately due. Each completed scan resets the next due time. Scans use a write transaction to prevent two workers claiming one due interval. Restarting catches up once. The worker never calls an AI provider or executes an objective.

Scans compare current wiki lines in the form `Claim: property = value`. Use the same key for comparable scope and revision. Keys ignore case and repeated spaces. Use a period for decimals and commas only for thousands. The engine compares simple numeric values with g, kg, mg, m, cm, mm, Pa, kPa or MPa exactly. Other values use text comparison. Unknown values use `?` or a blank. Different values indicate a possible conflict. Source quality, dates and applicability still require judgment. Free-form prose is not parsed for contradictions.

Other triggers include failed or outdated unrevised runs, requests for revision, different adopted budget limits for matching goal names and mixed reviewer ratings. A finding retains its ID while evidence is unchanged. A new source version can open a new question. A later scan retires obsolete findings and archives associated resolutions. The review history retains decisions.

Approve makes a proposal selectable in Goals. Its title and acceptance test become editable starting points. The user supplies evidence and impact assessment. Skills checks current approval again before drafting and saving. Dismiss suppresses the unchanged item. Resolve saves a reviewer conclusion with source IDs and wiki links without rewriting original claims. Reopen archives that resolution or revokes the previous approval for future runs. Previously saved drafts remain historical records. Approved work and recorded conclusions never authorize external action.
