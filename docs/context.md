# How BOBnet 2.3 works

[main_app.py](../main_app.py) selects a Streamlit view. The views share a pending snapshot in session state and a permanent SQLite journal. The workflow borrows staged review, evidence links and revision tracking from the public [Master-Developer](https://github.com/Robertstar2000/Master-Developer) design. No external application is connected.

| View | Implementation | Handoff |
| --- | --- | --- |
| Goals | [goals_agent.py](../agents/goals_agent.py) | Prepares an approved learning objective or an unsaved task, preserving any parent objective under current approval, with acceptance test, source, impact, a wiki page and up to three ranked prior lessons. |
| Knowledge review | [cognitive_agent.py](../agents/cognitive_agent.py) | Schedules local scans, shows retry history, and flags ambiguous scope, missing requirements and conflicting values. Records human decisions. |
| Wiki and graph | [wiki_agent.py](../agents/wiki_agent.py) | Searches current pages, stores variant and revision declarations and traces sources, objective rulings and feedback. |
| Ethics | [ethics_agent.py](../agents/ethics_agent.py) | Displays impact and supplies the approval controls used in Skills. The human makes the judgment. |
| Skills | [skills_agent.py](../agents/skills_agent.py) | Validates objective approval and explains retrieval and budget options. Runs a local assessment or optional OpenAI draft, checks the result and saves the approved run request and its output. |
| Personality | [personality_agent.py](../agents/personality_agent.py) | Displays the model instructions for plain language, uncertainty and human ownership. |
| Self Improvement | [self_improvement_agent.py](../agents/self_improvement_agent.py) | Compares revisions, rates lessons and records decisions. Adoption rechecks the current approval. Only Adopt adds a lesson to the wiki. No source edits occur. |
| Replication | [replication_agent.py](../agents/replication_agent.py) | Previews a limited JSON package for a current adopted run. Suspended results are excluded. Downloads require confirmation. No directory copy, deployment or posting occurs. |
| Project context | [project_context.py](../utils/project_context.py) | Searches the public guide without reading the private journal. |

## SQLite graph and wiki

[Storage](../utils/memory_store.py) opens a local database. [Wiki schema](../utils/wiki.py) creates the page and link tables and exposes nodes, edges, current_pages and outdated as SQL views. Every write uses a transaction. A stale page edit is rejected if the expected prior version differs.

- R identifies a saved run. A revision points back to its parent. A citation pins one exact page version. A learned lesson points to the decision that supplied it.
- D identifies an append-only review with reviewer, time, decision and note. The latest decision controls eligibility.
- V identifies one objective ruling. A task points to its exact approval. An approval points to the evidence used to create the objective. Retest references can point to obsolete material without making the new measurement obsolete.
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

[The review engine](../utils/cognition.py) stores project schedules, retry state, cycles, objective snapshots and append-only rulings. Reviews start disabled. Interval choices are one hour, six hours, one day and one week. Enabling a schedule makes the first scan due immediately. Each successful scan resets the deadline. A write transaction rechecks the due time so two workers cannot both claim the same interval. Restarting catches up once per due project. A scan never calls a model or executes an objective.

### Failure handling

Each due project runs independently. Failed scans roll back. If the journal is writable, the worker records the error class, keeps the original due time and schedules a retry after 1, 2, 4, 8, 16, 32 and then 60 minutes. Retrying requires a running watcher, a scheduled invocation or a workspace visit. Scan now bypasses the delay. A success or schedule change clears it. A one-shot worker exits with code 1 if any attempted scan fails. The watcher also retries journal access errors. If the journal itself cannot accept writes, consult worker stderr. Database-wide failures can delay every project.

### Claim and requirement format

[The parser](../utils/evidence.py) reads each current wiki page line by line. Use one declaration per line.

| Entry | Effect |
| --- | --- |
| `Variant: A` | Groups the entire page by a normalized variant name. Unlabeled pages form their own group. |
| `Revision: 2` | Identifies a source edition. Use Edit on the same page to supersede its previous version. |
| `Require: dry mass` | Requests a Gap when no value exists in this project and variant, even if no claim has been entered. |
| `Claim: dry mass = 2 kg` | Supplies a value. Repeat a property on another line or another page to compare evidence. |

Property keys and labels ignore case and repeated spaces. Include units in the value. Use a period for decimals and commas only for thousands. The engine compares simple decimals in g, kg, mg, m, cm, mm, Pa, kPa and MPa exactly. Other values use text comparison. Two different known values produce a Conflict. Unknowns use `?` or a blank. With one known value, a missing entry produces Incomplete source. Without a known value, a required property or explicit unknown produces Gap. Properties absent from both requirements and claims cannot be inferred.

Different explicit variants are separate. A Scope prompt can flag multiple labels on a page, differing revision labels, different Version, Variant or Rev hints in titles and sources, or a separate page beginning a line with Supersedes. These limited hints never select a winner. Review ambiguous pages, supply explicit labels and archive obsolete standalone pages. The engine cannot evaluate free-form scientific conclusions.

### Review authority

A pending or rejected edit does not remove an adopted limit from conflict checks. An adopted current successor replaces its ancestors. Withdraw the successor to restore the previous eligible baseline. Other triggers include failed or outdated unrevised checks, requests for revision and mixed reviewer ratings. With unchanged evidence the same objective keeps its ID. A scan retires obsolete questions and archives their resolution pages.

Approve makes an objective selectable in Goals. The title and test are editable. Supply evidence and impact details, then review the proposed action separately. A revision retains the original objective. Skills checks current approval before drafting. Storage repeats the check before saving and adopting. Reopen revokes the approval for that version. A later approval permits a fresh draft. Changes to cited pages and decisions, including evidence reached through an approval, propagate through the dependency graph and suspend affected lessons from recall, active feedback and export. Historical records remain visible. Closing a question alone does not revoke an otherwise valid lesson.

Dismiss suppresses the unchanged item. Resolve records a human conclusion with one link per distinct source page. The snapshot retains every claim. Reopen archives the resolution. No ruling authorizes external action.
