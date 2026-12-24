# BOBnet 2.3

BOBnet is a local, single-user Streamlit assistant inspired by Bob Mills. Its mission is to support sentient wellbeing through ethical AI tools. It records goals, checks drafts, links evidence in a SQLite wiki and reuses lessons that a human reviewer adopts. BOBnet cannot speak or approve work on Bob’s behalf.

## Upgrading from 2.2

Stop the UI and any worker. Back up the entire journal directory before the first connection. Version 2.3 adds persistent retries and rebuilds SQLite graph views to trace objective approvals. Existing records stay in place. Use the same version for all processes. To roll back, stop both processes, preserve any newer data separately, and restore the prior code and matching backup.

## Start

Use Python 3.11 or 3.12 in an activated virtual environment. From the repository root run

```sh
python -m pip install -r requirements.txt
python evaluate_system.py
python -m streamlit run main_app.py --server.address 127.0.0.1
```

Local planning works without credentials. For optional model drafting set OPENAI_API_KEY and BOBNET_MODEL in the launching process. Use a model available to your account that accepts text through the Responses API. Do not put credentials in a project, a wiki page or source control.

## Try a complete review

1. In Goals select the 10 kg example and prepare the snapshot.
2. In Skills inspect the data, confirm the review and run locally. The 6 kg and 5 kg allocations exceed the limit by 1 kg.
3. In Self Improvement select Revise, identify the reviewer and describe what must change.
4. In Goals select that revision and change the example quantities to 6,4. Prepare and rerun in Skills. Inspect the new result and compare it with the parent.
5. Adopt a supported lesson in Self Improvement. Open Wiki and graph to see the page, decision and run together. Create a linked page or cite a page in another goal.
6. Preview the adopted draft under Replication before downloading JSON. Withdraw a decision to remove the lesson from future recall.

## Run a recurring knowledge review

1. In Wiki and graph, create two pages with different sources. On separate pages enter `Claim: fixture mass = 5 kg` and `Claim: fixture mass = 6 kg`. A question mark in place of a value records a gap.
2. Open Knowledge review, enter your name and select Scan now. Compare the original evidence. Choose Resolve to record a supported conclusion or Approve to propose further investigation in Goals. Review and run each task separately.
3. To opt in, choose a schedule and apply it. For background checks run `python review_worker.py --watch` in a second terminal with the same environment and account. The worker polls once per minute. For an existing OS scheduler use `python review_worker.py` without the flag. No host service is installed.
4. Choose Off and apply to disable a project. Stop the worker with Ctrl+C. Without a running worker the next workspace visit performs one overdue scan.

## Compare design variants

Create one wiki page per configuration. For example, enter the following lines on one page.

```text
Variant: A
Revision: 2
Require: fixture mass
Require: design pressure
Claim: fixture mass = 2 kg
```

Scan now proposes a measurement for the missing design pressure. A separate page marked `Variant: B` can specify a different mass without creating a conflict with A. Edit the original page to supersede it. Revision numbers alone never retire a record. Where dates or scope are unclear, confirm the controlling source before acting.

Review failures appear in Knowledge review. Automatic retries start after one minute and double up to one hour. Other projects can continue. Reopening an approval suspends dependent lessons and blocks adoption of stale drafts. Start a fresh revision under current approval.

Read [review rules and limits](docs/context.md#periodic-knowledge-review) before relying on results.

## Teach the next run

Repeat the fixture example after adopting a lesson. Skills shows which prior lessons match the goal, how they connect to your chosen wiki page and what reviewers thought. In Self Improvement rate each lesson Helpful, Unhelpful or Unrated before recording a decision. The next prepared task uses the new ranking. A vote changes relevance only. It cannot override an acceptance check.

See [how ranking works](docs/context.md#learning-from-review) for the exact scoring and withdrawal rules.

## Privacy and continuity

The local journal defaults to `~/.bobnet/journal.db`. Set BOBNET_HOME to choose a different data directory. The file contains plaintext drafts, sources, review notes and historical versions. Protect it with local account permissions. Back up the directory with BOBnet stopped. Old ChromaDB data remains untouched and is not imported. Project names group records within one trusted account. Anyone with access to this instance can view all projects.

Model requests require an explicit choice in Skills. The displayed context can include wiki text, authors, reviewer guidance and prior lessons. Review it before sending. No model call is required for the walkthrough. Arithmetic checks assume consistent units. A passing result gives no assurance of factual accuracy or physical safety.

[Architecture and wiki](docs/context.md) · [Project principles](docs/project-principles.md) · [Status](docs/status-and-roadmap.md) · [Field notes](docs/field-notes-from-a-running-agent.md)
