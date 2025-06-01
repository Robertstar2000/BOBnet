import unittest
from unittest.mock import MagicMock, patch, call
import json
from datetime import datetime, timezone
import uuid

# Assuming agent_messaging.py is in utils/
# This requires utils to be in PYTHONPATH or tests run from project root
from utils import agent_messaging
# If ToolServerConfig was moved to a shared types file, adjust import if needed by tested module.
# For agent_messaging, it doesn't directly use ToolServerConfig.

class TestAgentMessaging(unittest.TestCase):

    @patch('utils.agent_messaging.get_collection') # Patch where get_collection is LOOKED UP
    def test_post_task_request(self, mock_get_collection):
        mock_collection_instance = MagicMock()
        mock_get_collection.return_value = mock_collection_instance

        fixed_uuid_obj = uuid.uuid4() # Keep as object for .hex
        fixed_timestamp = datetime.now(timezone.utc).isoformat()

        with patch('utils.agent_messaging._generate_message_id', return_value=fixed_uuid_obj.hex), \
             patch('utils.agent_messaging._get_current_timestamp', return_value=fixed_timestamp):

            task_id = agent_messaging.post_task_request(
                from_agent="test_sender",
                to_agent="test_receiver",
                request_content={"data": "test_payload"},
                request_id="custom_id_123" # Test with custom ID
            )
            self.assertEqual(task_id, "custom_id_123")

            expected_message_id = "custom_id_123"
            expected_message = {
                "message_id": expected_message_id,
                "timestamp": fixed_timestamp,
                "from_agent": "test_sender",
                "to_agent": "test_receiver",
                "message_type": "task_request",
                "status": "pending",
                "request_content": {"data": "test_payload"},
                "response_content": None,
                "related_message_id": None
            }
            expected_document_content = json.dumps(expected_message)
            expected_metadata = {
                "message_id": expected_message_id,
                "from_agent": "test_sender",
                "to_agent": "test_receiver",
                "message_type": "task_request",
                "status": "pending",
                "timestamp": fixed_timestamp
            }
            mock_collection_instance.add.assert_called_once_with(
                ids=[expected_message_id],
                documents=[expected_document_content],
                metadatas=[expected_metadata]
            )

        # Test with generated ID
        mock_collection_instance.reset_mock()
        with patch('utils.agent_messaging._generate_message_id', return_value=fixed_uuid_obj.hex), \
             patch('utils.agent_messaging._get_current_timestamp', return_value=fixed_timestamp):
            task_id_gen = agent_messaging.post_task_request(
                from_agent="test_sender_gen",
                to_agent="test_receiver_gen",
                request_content="simple string request"
            )
            self.assertEqual(task_id_gen, fixed_uuid_obj.hex)

            expected_gen_message = {
                "message_id": fixed_uuid_obj.hex,
                "timestamp": fixed_timestamp,
                "from_agent": "test_sender_gen",
                "to_agent": "test_receiver_gen",
                "message_type": "task_request",
                "status": "pending",
                "request_content": "simple string request",
                "response_content": None,
                "related_message_id": None
            }
            expected_gen_doc = json.dumps(expected_gen_message)
            expected_gen_meta = {
                "message_id": fixed_uuid_obj.hex,
                "from_agent": "test_sender_gen",
                "to_agent": "test_receiver_gen",
                "message_type": "task_request",
                "status": "pending",
                "timestamp": fixed_timestamp
            }
            mock_collection_instance.add.assert_called_once_with(
                ids=[fixed_uuid_obj.hex],
                documents=[expected_gen_doc],
                metadatas=[expected_gen_meta]
            )


    @patch('utils.agent_messaging.get_collection')
    def test_get_pending_tasks_found_and_sorted(self, mock_get_collection):
        mock_collection_instance = MagicMock()
        mock_get_collection.return_value = mock_collection_instance

        task_doc1 = {"message_id": "t1", "timestamp": "2023-01-01T10:00:00Z", "request_content": "task1", "to_agent": "test_agent", "status": "pending", "message_type": "task_request"}
        task_doc2 = {"message_id": "t2", "timestamp": "2023-01-01T09:00:00Z", "request_content": "task2", "to_agent": "test_agent", "status": "pending", "message_type": "task_request"}
        task_doc3 = {"message_id": "t3", "timestamp": "2023-01-01T11:00:00Z", "request_content": "task3", "to_agent": "test_agent", "status": "pending", "message_type": "task_request"}

        # ChromaDB get might not return sorted by timestamp, so our function fetches more and sorts
        mock_chroma_response = {
            'ids': ['t1', 't2', 't3'],
            'documents': [json.dumps(task_doc1), json.dumps(task_doc2), json.dumps(task_doc3)],
            'metadatas': [ # metadata used by filter, but full doc is parsed in our func
                {"to_agent": "test_agent", "status": "pending", "message_type": "task_request"},
                {"to_agent": "test_agent", "status": "pending", "message_type": "task_request"},
                {"to_agent": "test_agent", "status": "pending", "message_type": "task_request"}
            ]
        }
        mock_collection_instance.get.return_value = mock_chroma_response

        tasks = agent_messaging.get_pending_tasks(agent_name="test_agent", limit=2)

        expected_where_filter = {
            "$and": [
                {"to_agent": "test_agent"},
                {"status": "pending"},
                {"message_type": "task_request"}
            ]
        }
        # agent_messaging fetches limit * 5 for sorting, so 2 * 5 = 10
        mock_collection_instance.get.assert_called_once_with(
            where=expected_where_filter,
            limit=10, # Fetches more for robust sorting
            include=["documents", "metadatas"]
        )
        self.assertEqual(len(tasks), 2)
        self.assertEqual(tasks[0]['message_id'], 't2') # task_doc2 is oldest
        self.assertEqual(tasks[1]['message_id'], 't1') # task_doc1 is next

    @patch('utils.agent_messaging.get_collection')
    def test_get_pending_tasks_none_found(self, mock_get_collection):
        mock_collection_instance = MagicMock()
        mock_get_collection.return_value = mock_collection_instance
        mock_collection_instance.get.return_value = {'ids': [], 'documents': [], 'metadatas': []}

        tasks = agent_messaging.get_pending_tasks(agent_name="test_agent")
        self.assertEqual(len(tasks), 0)

    @patch('utils.agent_messaging.get_collection')
    def test_update_task_status_success(self, mock_get_collection):
        mock_collection_instance = MagicMock()
        mock_get_collection.return_value = mock_collection_instance

        original_message_id = "task_to_update"
        original_timestamp = "2023-01-01T12:00:00Z"
        original_message_dict = {
            "message_id": original_message_id, "timestamp": original_timestamp,
            "from_agent": "sender", "to_agent": "receiver", "status": "pending",
            "message_type": "task_request", "request_content": "original", "response_content": None
        }
        original_metadata_dict = {
            "message_id": original_message_id, "from_agent": "sender", "to_agent": "receiver",
            "message_type": "task_request", "status": "pending", "timestamp": original_timestamp
        }
        mock_collection_instance.get.return_value = {
            'ids': [original_message_id],
            'documents': [json.dumps(original_message_dict)],
            'metadatas': [original_metadata_dict]
        }

        fixed_update_timestamp = datetime.now(timezone.utc).isoformat()
        with patch('utils.agent_messaging._get_current_timestamp', return_value=fixed_update_timestamp):
            success = agent_messaging.update_task_status(
                message_id=original_message_id,
                status="complete",
                response_content={"result": "done"}
            )
            self.assertTrue(success)

            args, kwargs = mock_collection_instance.add.call_args
            self.assertEqual(kwargs['ids'], [original_message_id])

            updated_doc_str = kwargs['documents'][0]
            updated_metadata = kwargs['metadatas'][0]

            updated_doc = json.loads(updated_doc_str)
            self.assertEqual(updated_doc["status"], "complete")
            self.assertEqual(updated_doc["response_content"], {"result": "done"})
            self.assertEqual(updated_doc["timestamp"], fixed_update_timestamp)

            self.assertEqual(updated_metadata["status"], "complete")
            self.assertEqual(updated_metadata["timestamp"], fixed_update_timestamp)
            # Ensure other metadata fields are preserved
            self.assertEqual(updated_metadata["from_agent"], "sender")


    @patch('utils.agent_messaging.get_collection')
    def test_update_task_status_not_found(self, mock_get_collection):
        mock_collection_instance = MagicMock()
        mock_get_collection.return_value = mock_collection_instance
        mock_collection_instance.get.return_value = {'ids': [], 'documents': [], 'metadatas': []}

        success = agent_messaging.update_task_status("nonexistent_id", "complete")
        self.assertFalse(success)
        mock_collection_instance.add.assert_not_called()


    @patch('utils.agent_messaging.get_collection')
    def test_get_task_by_id_found(self, mock_get_collection):
        mock_collection_instance = MagicMock()
        mock_get_collection.return_value = mock_collection_instance

        task_doc = {"message_id": "t1", "content": "details"}
        mock_collection_instance.get.return_value = {
            'ids': ['t1'], 'documents': [json.dumps(task_doc)], 'metadatas': [{}]
        }

        retrieved_task = agent_messaging.get_task_by_id("t1")
        self.assertEqual(retrieved_task, task_doc)
        mock_collection_instance.get.assert_called_once_with(ids=["t1"], include=["documents"])

    @patch('utils.agent_messaging.get_collection')
    def test_get_task_by_id_not_found(self, mock_get_collection):
        mock_collection_instance = MagicMock()
        mock_get_collection.return_value = mock_collection_instance
        mock_collection_instance.get.return_value = {'ids': [], 'documents': [], 'metadatas': []}

        retrieved_task = agent_messaging.get_task_by_id("notfound")
        self.assertIsNone(retrieved_task)

if __name__ == '__main__':
    unittest.main()
