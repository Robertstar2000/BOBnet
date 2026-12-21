# Status and roadmap

A plain-language snapshot of what BOBnet does today, what is only simulated,
and what would need to exist before the prototype could be trusted with real
tasks. [context.md](context.md) describes the mechanics view by view;
[../AGENTS.md](../AGENTS.md) states the contributor rules.

## Implemented vs. simulated vs. proposed

| Capability | Status | Evidence in the source |
| --- | --- | --- |
| Sidebar dispatch to six agent views | Implemented | `main_app.py` maps names to async `run()` functions and awaits one selection per rerun. |
| Searchable read-only project context | Implemented | `utils/project_context.py` matches all query terms across name, path, behavior, and guidance; covered by `tests/test_context.py`. |
| Goals / Ethics / Personality | Fixed text | Each view sleeps briefly and displays a preset message; Ethics always shows `PASSED`. |
| Skills dispatch | Simulated | `utils/agent_manager.py` sleeps and returns `Task 'generate_code' executed.` No code is generated. |
| Self-improvement | Partially implemented, unsafe by default | A hard-coded 0.85 rate triggers a string-replacement edit of `agents/skills_agent.py`, a log append, and a ChromaDB reflection, with no approval, test, or rollback. |
| Replication | Local copy only | Phrase checks, then `shutil.copytree` to `replica_instance/` plus a manifest. The "deployed / running" messages are display text. |
| Memory | Implemented, with caveats | ChromaDB persistence under `logs/chroma_memory`; IDs from `hash()` can change across processes. `shared_memory.json` is unused by the agent path. |
| Evaluation | Pattern scoring | `evaluate_system.py` awards points for source patterns; the loop repeats without editing, so an unchanged tree scores the same every pass. |
| Agent-to-agent handoff | Proposed | The fixture-plate example in `context.md` is a design sketch. Views do not pass results to each other. |
| External posting | Stub | `utils/api_dispatcher.py` prints content and returns `{"status": "queued"}`. Nothing is posted or durably queued. |

## Known risks, in priority order

1. **Unapproved source edits.** Opening Self Improvement can modify tracked
   code. Gate the edit behind explicit approval, show the diff first, run
   the context tests, and keep a rollback point.
2. **Replica data leakage.** The copy can include `.git`, environment files,
   and private reflections. Package an allowlist of reviewed files instead
   of copying the tree, and verify the manifest against the package.
3. **Ethics as decoration.** A fixed `PASSED` invites false confidence.
   Either evaluate a concrete proposed action against stated criteria with a
   recorded decision, or label the view as a values display only.
4. **Unmeasured improvement claims.** Replace the hard-coded success rate
   with counted outcomes (passed checks out of attempted checks, blocked
   checks listed separately) before recording reflections as progress.
5. **Memory identity.** Use a stable content hash for document IDs so
   deduplication works across restarts, and decide whether
   `shared_memory.json` is part of the design or should be removed.

## Suggested next steps

- Add an approval-and-audit record for any file write: task ID, parent
  revision, source, evidence, result, uncertainty, and reviewer.
- Turn one view end-to-end real before widening scope — for example, Skills
  producing a small artifact plus an independent check of that artifact,
  with Ethics recording who approved it.
- Keep the context index, this file, and `context.md` updated in the same
  change as any behavior change, so the documentation never claims more
  than the code does.
