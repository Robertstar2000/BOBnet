
import chromadb
from chromadb.config import Settings

client = chromadb.Client(Settings(
    chroma_db_impl="duckdb+parquet",
    persist_directory="logs/chroma_memory"
))

def get_collection(name="bobnet"):
    return client.get_or_create_collection(name=name)

def store_memory(content, metadata=None):
    collection = get_collection()
    doc_id = str(hash(content))
    collection.add(documents=[content], ids=[doc_id], metadatas=[metadata or {}])

def search_memory(query):
    collection = get_collection()
    return collection.query(query_texts=[query], n_results=3)
