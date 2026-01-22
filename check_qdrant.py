from qdrant_client import QdrantClient
from pathlib import Path

# Use local path
qdrant_path = Path("./qdrant_data")
print(f"Qdrant path: {qdrant_path.resolve()}")
print(f"Qdrant path exists: {qdrant_path.exists()}")

client = QdrantClient(path=str(qdrant_path))

# List collections
collections = client.get_collections()
print(f"\nCollections: {[c.name for c in collections.collections]}")

# Get collection info
try:
    info = client.get_collection("trading_logs")
    print(f"\ntrading_logs collection:")
    print(f"  Points count: {info.points_count}")
    print(f"  Vectors config: {info.config.params.vectors}")
except Exception as e:
    print(f"Error getting collection: {e}")

# Sample search
try:
    from src.embedding import Embedder
    embedder = Embedder()
    query_vec = embedder.embed(["APOLLO-EQ order status"])[0]
    
    results = client.search(
        collection_name="trading_logs",
        query_vector=query_vec,
        limit=3
    )
    print(f"\nSample vector search results:")
    for r in results:
        print(f"  Score: {r.score:.3f}, Payload: {r.payload.get('trading_symbol')}, Status: {r.payload.get('order_status')}")
except Exception as e:
    print(f"Error searching: {e}")
