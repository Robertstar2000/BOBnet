import json
import uuid
from datetime import datetime, timezone
from typing import List, Dict, Optional, Any

try:
    from utils.memory_store import get_collection
except ImportError:
    # This might happen if script is run standalone or paths are not set up for direct execution
    print("Warning: Could not import get_collection from utils.memory_store. Agent messaging will not work with real DB.")
    # Provide a dummy get_collection if needed for basic script loading without error
    def get_collection(name="agent_messages"):
        print(f"Warning: Using dummy get_collection for '{name}'. No actual DB interaction.")
        class DummyCollection:
            _data = {} # Simple dict to store data for dummy
            _metas = {}

            def add(self, ids, documents, metadatas):
                for i, doc_id in enumerate(ids):
                    self._data[doc_id] = documents[i]
                    self._metas[doc_id] = metadatas[i]
                print(f"DummyCollection: Added/Updated {len(ids)} items.")

            def get(self, ids=None, where=None, limit=None, include=None):
                # Simplified dummy get: supports ids or basic where filter for 'to_agent' and 'status'
                # Does not fully implement complex $and or limit for this dummy version
                print(f"DummyCollection: Get called with ids={ids}, where={where}, limit={limit}")
                doc_ids = []
                docs = []
                metas = []

                if ids:
                    for doc_id in ids:
                        if doc_id in self._data:
                            doc_ids.append(doc_id)
                            docs.append(self._data.get(doc_id))
                            metas.append(self._metas.get(doc_id))
                elif where:
                    # Very basic where filter for dummy
                    target_agent = where.get("to_agent") or (where.get("$and")[0].get("to_agent") if where.get("$and") else None)
                    target_status = where.get("status") or (where.get("$and")[1].get("status") if where.get("$and") else None)

                    for doc_id, meta_item in self._metas.items():
                        match = True
                        if target_agent and meta_item.get("to_agent") != target_agent:
                            match = False
                        if target_status and meta_item.get("status") != target_status:
                            match = False
                        if match:
                            doc_ids.append(doc_id)
                            docs.append(self._data.get(doc_id))
                            metas.append(meta_item)

                if limit and len(doc_ids) > limit: # Apply limit if dummy data exceeds
                    doc_ids = doc_ids[:limit]
                    docs = docs[:limit]
                    metas = metas[:limit]

                return {'ids': doc_ids, 'documents': docs, 'metadatas': metas}

            def query(self, query_texts=None, where=None, n_results=1, include=None):
                # Dummy query is same as get for simplicity
                return self.get(where=where, limit=n_results, include=include)

        return DummyCollection()

AGENT_MESSAGE_COLLECTION_NAME = "agent_messages_v2" # Use a distinct collection name

def _generate_message_id() -> str:
    """Generates a unique message ID."""
    return uuid.uuid4().hex

def _get_current_timestamp() -> str:
    """Returns the current UTC timestamp in ISO 8601 format."""
    return datetime.now(timezone.utc).isoformat()

def post_task_request(from_agent: str, to_agent: str, request_content: Any, request_id: Optional[str] = None) -> str:
    """
    Posts a new task request to the agent message store.

    Args:
        from_agent: Name of the sending agent.
        to_agent: Name of the recipient agent.
        request_content: The content of the request (can be any JSON-serializable type).
        request_id: Optional. If provided, uses this as message_id. Otherwise, generates a new one.

    Returns:
        The unique message_id of the posted task.
    """
    collection = get_collection(AGENT_MESSAGE_COLLECTION_NAME)

    message_id = request_id if request_id else _generate_message_id()
    current_time = _get_current_timestamp()

    message = {
        "message_id": message_id,
        "timestamp": current_time,
        "from_agent": from_agent,
        "to_agent": to_agent,
        "message_type": "task_request",
        "status": "pending", # "pending", "processing", "complete", "failed"
        "request_content": request_content,
        "response_content": None,
        "related_message_id": None
    }

    document_content = json.dumps(message)
    metadata = {
        "message_id": message_id,
        "from_agent": from_agent,
        "to_agent": to_agent,
        "message_type": "task_request",
        "status": "pending",
        "timestamp": current_time
    }

    try:
        collection.add(
            ids=[message_id],
            documents=[document_content],
            metadatas=[metadata]
        )
        print(f"AgentMessage: Posted task '{message_id}' from '{from_agent}' to '{to_agent}'.")
        return message_id
    except Exception as e:
        print(f"Error posting task request to ChromaDB: {e}")
        raise

def get_pending_tasks(agent_name: str, limit: int = 1) -> List[Dict]:
    """
    Retrieves pending tasks for a specific agent.
    Tasks are sorted by timestamp (oldest first).
    """
    collection = get_collection(AGENT_MESSAGE_COLLECTION_NAME)

    where_filter = {
        "$and": [
            {"to_agent": agent_name},
            {"status": "pending"},
            {"message_type": "task_request"}
        ]
    }

    try:
        results = collection.get( # Chroma's get can filter with where and supports limit
            where=where_filter,
            limit=limit * 5, # Fetch more to sort in application code, as Chroma's order by metadata isn't direct
            include=["documents", "metadatas"]
        )

        tasks = []
        if results and results['documents']:
            for doc_str in results['documents']: # Assuming metadatas are parallel if needed
                try:
                    task_message = json.loads(doc_str)
                    tasks.append(task_message)
                except json.JSONDecodeError:
                    print(f"Error decoding task document: {doc_str}")

        # Sort by timestamp to get older tasks first (simulating FIFO)
        tasks.sort(key=lambda t: t.get("timestamp", ""))

        return tasks[:limit] # Apply limit after sort
    except Exception as e:
        print(f"Error retrieving pending tasks from ChromaDB for '{agent_name}': {e}")
        return []

def update_task_status(message_id: str, status: str, response_content: Optional[Any] = None) -> bool:
    """
    Updates the status and optionally the response content of a task.
    """
    collection = get_collection(AGENT_MESSAGE_COLLECTION_NAME)
    current_time = _get_current_timestamp()

    try:
        existing_results = collection.get(ids=[message_id], include=["documents", "metadatas"])

        if not existing_results or not existing_results['ids'] or not existing_results['documents'][0]:
            print(f"Error updating task: Message ID '{message_id}' not found or document is empty.")
            return False

        old_document_content = existing_results['documents'][0]
        old_metadata = existing_results['metadatas'][0]

        message = json.loads(old_document_content)

        message["status"] = status
        message["timestamp"] = current_time
        if response_content is not None:
            message["response_content"] = response_content

        new_metadata = old_metadata.copy()
        new_metadata["status"] = status
        new_metadata["timestamp"] = current_time

        new_document_content = json.dumps(message)

        collection.add( # Upsert
            ids=[message_id],
            documents=[new_document_content],
            metadatas=[new_metadata]
        )
        print(f"AgentMessage: Updated task '{message_id}' to status '{status}'.")
        return True
    except Exception as e:
        print(f"Error updating task status in ChromaDB for '{message_id}': {e}")
        return False

def get_task_by_id(message_id: str) -> Optional[Dict]:
    """Retrieves a specific task/message by its ID."""
    collection = get_collection(AGENT_MESSAGE_COLLECTION_NAME)
    try:
        results = collection.get(ids=[message_id], include=["documents"])
        if results and results['documents'] and results['documents'][0]:
            return json.loads(results['documents'][0])
        return None
    except Exception as e:
        print(f"Error retrieving task by ID from ChromaDB for '{message_id}': {e}")
        return None

# --- Example Usage (for potential direct testing) ---
if __name__ == '__main__':
    print("Agent Messaging System - Example Usage")

    # Ensure the collection is created if it doesn't exist (dummy will simulate)
    get_collection(AGENT_MESSAGE_COLLECTION_NAME)
    print(f"Using message collection: {AGENT_MESSAGE_COLLECTION_NAME}")

    # Example: goals_agent posts a task for skills_agent
    print("\nPosting a new task from goals_agent to skills_agent...")
    task_id = post_task_request(
        from_agent="goals_agent",
        to_agent="skills_agent",
        request_content={"action": "search_web", "query": "latest AI news"}
    )
    print(f"Task posted with ID: {task_id}")

    # Example: skills_agent retrieves pending tasks
    print("\nSkills_agent checking for pending tasks...")
    pending_tasks = get_pending_tasks(agent_name="skills_agent", limit=5)
    if pending_tasks:
        for i, task in enumerate(pending_tasks):
            print(f"Pending Task {i+1}: ID={task['message_id']}, From={task['from_agent']}, Content={task['request_content']}")
            if i == 0 and task['message_id'] == task_id : # Process the task we just posted if it's the first one
                print(f"\nSkills_agent processing task ID: {task['message_id']}...")
                update_task_status(task['message_id'], status="processing")

                simulated_result = {"summary": "AI is advancing rapidly.", "links": ["link1", "link2"]}

                print(f"Skills_agent finished processing. Updating task ID: {task['message_id']} with result.")
                update_task_status(task['message_id'], status="complete", response_content=simulated_result)
    else:
        print("No pending tasks found for skills_agent.")

    # Example: goals_agent retrieves the completed task
    print(f"\nGoals_agent retrieving task ID: {task_id} to check for completion...")
    completed_task = get_task_by_id(task_id)
    if completed_task:
        print(f"Retrieved Task: ID={completed_task['message_id']}, Status={completed_task['status']}, Response={completed_task['response_content']}")
    else:
        print(f"Could not retrieve task ID: {task_id}")

    task_id_2 = post_task_request(
        from_agent="ethics_agent",
        to_agent="skills_agent",
        request_content={"action": "analyze_text", "text": "some complex ethical dilemma"}
    )
    print(f"\nTask posted with ID: {task_id_2} from ethics_agent")

    task_id_3 = post_task_request(
        from_agent="goals_agent",
        to_agent="skills_agent",
        request_content={"action": "summarize_data", "data_id": "xyz123"}
    )
    print(f"Task posted with ID: {task_id_3} from goals_agent (should be older for skills_agent if timestamps are close)")


    pending_for_skills = get_pending_tasks("skills_agent", limit=5)
    print(f"\nPending tasks for skills_agent now ({len(pending_for_skills)}):")
    for t in pending_for_skills:
        print(f"  ID: {t['message_id']}, Status: {t['status']}, From: {t['from_agent']}, Timestamp: {t['timestamp']}")

    # Test getting one by one
    print("\nGetting one pending task for skills_agent:")
    one_task = get_pending_tasks("skills_agent", limit=1)
    if one_task:
        print(f"  Got task ID: {one_task[0]['message_id']}, From: {one_task[0]['from_agent']}")
    else:
        print("  No task for skills_agent.")

    # Test updating a task that skills_agent might pick up
    if one_task and one_task[0]['message_id'] == task_id_2 : # Assuming task_id_2 is older if sorting works
         print(f"\nSkills_agent processing task ID: {task_id_2}...")
         update_task_status(task_id_2, status="processing")
         update_task_status(task_id_2, status="failed", response_content={"error": "Could not analyze text"})
         print(f"Task {task_id_2} marked as failed.")

    print("\nFinal check for tasks for skills_agent:")
    pending_for_skills_final = get_pending_tasks("skills_agent", limit=5)
    for t in pending_for_skills_final:
        print(f"  ID: {t['message_id']}, Status: {t['status']}, From: {t['from_agent']}")

    print("\nDone with example usage.")
