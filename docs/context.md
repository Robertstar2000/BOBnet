# How BOBnet works

This guide describes the source at [c9ebc6f](https://github.com/Robertstar2000/BOBnet/tree/c9ebc6f8b9575fdb1aa090cb33a4294391c0bd54) plus the read-only context view. The suggested workflow below is a proposal.

## Runtime map

BOBnet has two entry points. `main_app.py` runs the interactive Streamlit UI; `evaluate_system.py` is a separate command-line source-pattern check. Neither entry point starts a background agent network.

```mermaid
flowchart TD
    User[Browser user] --> App[main_app.py / Streamlit]
    App --> Context[Project context<br/>read-only index]
    App --> Fixed[Goals, Ethics, Personality<br/>fixed displays]
    App --> Skills[Skills<br/>simulated dispatch]
    Skills --> Manager[utils/agent_manager.py]
    App --> Improve[Self Improvement]
    Improve --> Source[agents/skills_agent.py]
    Improve --> Log[logs/system.log]
    Improve --> Memory[logs/chroma_memory]
    App --> Replica[Replication]
    Replica --> Copy[replica_instance/]
    Eval[evaluate_system.py] --> AgentSource[agent source files]
```

The arrows show calls or file access, not communication among autonomous services. In particular, the six sidebar views do not form a pipeline: Streamlit runs the selected view, and no shared task object carries output to another view. `shared_memory.json` is tracked but unused by these paths.

## Follow a request

[main_app.py](../main_app.py) maps six sidebar names to asynchronous run functions. It awaits one selection. Streamlit can rerun the script after a widget changes. A short asynchronous sleep simulates work in several views. The views do not automatically pass results to each other.

[Project context](../utils/project_context.py) has a separate read-only path. Search matches every whitespace-separated term across an agent’s name, source path, current behavior and suggested practice. It never queries personal reflections. The app still imports the agent modules at startup, which initializes the ChromaDB client.

| View | Implementation | What to verify |
| --- | --- | --- |
| Goals | [goals_agent.py](../agents/goals_agent.py) | Mission wording also affects the replication check. |
| Ethics | [ethics_agent.py](../agents/ethics_agent.py) | No proposed action is evaluated before PASSED appears. |
| Skills | [skills_agent.py](../agents/skills_agent.py) and [dispatcher](../utils/agent_manager.py) | The returned string is a simulated receipt. No code artifact is produced. |
| Personality | [personality_agent.py](../agents/personality_agent.py) | The persona description does not retrieve memory. |
| Self Improvement | [self_improvement_agent.py](../agents/self_improvement_agent.py) | The fixed 0.85 score triggers a proposed change below 0.95. A string replacement can edit Skills. Verify the diff and restart before testing. |
| Replication | [replication_agent.py](../agents/replication_agent.py) | Source phrase checks precede a local copy and manifest. The check does not validate future behavior. |

[api_dispatcher.py](../utils/api_dispatcher.py) prints the supplied content and returns a queued status. It has no external posting or durable queue implementation. Avoid passing sensitive text to it.

## What persists

- [logger.py](../utils/logger.py) appends to logs/system.log and prints the same message. The logs directory must exist when writing.
- [memory_store.py](../utils/memory_store.py) uses logs/chroma_memory and the bobnet collection. Search requests three results. Python's built-in string hash can change between processes, so repeated content may receive different IDs across restarts.
- The Self Improvement view writes before rendering search results. Entering a query can trigger another reflection. A stored reflection is a record of a claim, not an independent measurement.
- shared_memory.json is separate from ChromaDB. The current agent path does not read or write that JSON file.
- Replication skips logs, bytecode caches and replica_instance. It can still copy .git, local environment files and workspace data. A Git ignore rule alone does not filter a Python directory copy.

## How to interpret evaluation

[evaluate_system.py](../evaluate_system.py) assigns up to 3.33 points for self-improvement patterns, 3.33 for replication patterns and 3.34 for mission-related words. Below 9.5 it repeats up to 50 times without editing the system. The same unchanged source can receive the same score on every pass. Measure actual outcomes separately.

## Proposed handoff for an engineering task

The public [Master-Developer project](https://github.com/Robertstar2000/Master-Developer) provides a useful example of a staged design review. BOBnet has no live connection to that application.

Consider a fixture plate with four mounting holes. A reviewer should be able to follow a requirement from the brief to the drawing and back.

1. Goals records the drawing revision, requested dimensions and acceptance criteria. Missing tolerances remain open questions.
2. Ethics identifies who may approve fabrication and whether any supplied drawings may leave the workspace.
3. Skills produces a draft and records the input revision, tool version and artifact location. A separate check measures hole count and spacing against the brief.
4. Personality explains the result in plain language, including any unverified dimensions.
5. Self Improvement records the failed check, proposed fix and retest outcome. A revised hole pattern invalidates the previous drawing review.
6. Replication packages only reviewed files after explicit approval. A reviewer checks the manifest against the actual package.

A useful history entry links a task ID, parent revision, source, evidence, result, uncertainty and reviewer. Track passed checks out of attempted checks and list blocked checks separately. Keep prior revisions so a reviewer can see what changed. These records and approval gates are proposed extensions.

## Maintaining this guide

When changing an agent, update its entry in [project_context.py](../utils/project_context.py), review the matching row here and run the context tests. Keep private prompts, local reflections, credentials and generated replicas outside the public source tree.

[Field notes from a running agent system](field-notes-from-a-running-agent.md) collects external operational evidence relevant to the proposed extensions above. It describes a different system and is not a claim about BOBnet.
