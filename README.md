
# BOBnet Core - Autonomous Agent System for Ethical AI Deployment

**BOBnet Core** is a modular Streamlit-based framework for simulating, deploying, and evolving the persona of Bob Mils—a technologist and ethical futurist—through distributed AI agents.

## System Overview

### Main Interface
- `main_app.py`: Streamlit UI for all agents

### Agents
- `goals_agent.py`: Plans and tracks objectives
- `ethics_agent.py`: Validates actions by ethical logic
- `skills_agent.py`: Executes functional tasks
- `personality_agent.py`: Preserves Bob’s tone and style
- `self_improvement_agent.py`: Reflection cycles + feedback loop
- `replication_agent.py`: Encodes Bob across formats

### Utils
- `agent_manager.py`: Async task dispatcher
- `logger.py`: Logs internal messages
- `memory_store.py`: Persistent vector memory via ChromaDB
- `api_dispatcher.py`: Outbound API posting (GitHub, social)

## Setup

```bash
pip install -r requirements.txt
streamlit run main_app.py
```

Or upload to Streamlit Cloud and point to `main_app.py`.

