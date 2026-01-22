#!/bin/bash
# Wait for Qdrant to be ready, then start API
echo "Waiting for Qdrant to be ready..."
sleep 10

# Check if Qdrant is ready
until curl -s http://qdrant:6333/health 2>/dev/null; do
  echo "Qdrant is ready, starting API..."
  break
done

# Start the API
exec uvicorn src.api.main:app --host 0.0.0.0 --port 8000
